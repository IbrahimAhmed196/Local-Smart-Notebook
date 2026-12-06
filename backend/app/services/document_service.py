"""Document management: upload, list, download, update, delete."""
import logging
import uuid
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import ConflictError, InvalidFileError, NotFoundError
from app.core.security import sanitize_filename
from app.database.models import Conversation, Document, DocumentStatus, Notebook, User
from app.database.repositories import document_repo as repo
from app.ingestion import pipeline
from app.services.file_validation import MIME_TYPES, get_extension, validate_content
from app.services import file_storage

log = logging.getLogger(__name__)
SPREADSHEET_TYPES = frozenset({"csv", "xlsx", "xlsm", "xls"})


def is_spreadsheet(file_type: str | None) -> bool:
    return (file_type or "").lower().lstrip(".") in SPREADSHEET_TYPES


def get_owned_notebook_or_404(db: Session, notebook_id: int, user: User) -> Notebook:
    """The notebook must exist AND belong to `user`. Both cases answer 404, so nobody
    can find out which notebook ids exist."""
    notebook = db.get(Notebook, notebook_id)
    if notebook is None or notebook.user_id != user.id:
        raise NotFoundError("Notebook not found.")
    return notebook


def get_owned_conversation_in_notebook_or_404(
    db: Session, conversation_id: int, notebook_id: int | None, user: User
) -> Conversation:
    conv = db.get(Conversation, conversation_id)
    if conv is None or conv.notebook.user_id != user.id:
        raise NotFoundError("Conversation not found.")
    if notebook_id is not None and conv.notebook_id != notebook_id:
        raise NotFoundError("Conversation not found in this notebook.")
    return conv


def upload_document(
    db: Session,
    user: User,
    notebook_id: int,
    upload: UploadFile,
    description: str | None = None,
    conversation_id: int | None = None,
) -> Document:
    get_owned_notebook_or_404(db, notebook_id, user)
    if conversation_id is not None:
        get_owned_conversation_in_notebook_or_404(db, conversation_id, notebook_id, user)

    filename = sanitize_filename(upload.filename or "")
    ext = get_extension(filename)                                   # 415

    file_type = ext.lstrip(".")
    raw_bytes: bytes | None = None
    tmp, size, digest = file_storage.save_temp(upload.file, settings.max_upload_bytes)  # 413
    try:
        if size == 0:
            raise InvalidFileError("The uploaded file is empty.")
        validate_content(tmp, ext)                                  # 400
        existing = repo.get_by_hash(db, notebook_id, digest, conversation_id=conversation_id)
        if existing:
            scope_label = "chat" if conversation_id is not None else "notebook"
            raise ConflictError(
                f"This file already exists in the {scope_label} as '{existing.filename}' "
                f"(document id {existing.id})."
            )
        if is_spreadsheet(file_type):
            raw_bytes = tmp.read_bytes()
            file_storage.discard(tmp)
            relative = f"db://notebook_{notebook_id}/{uuid.uuid4().hex}{ext}"
        else:
            relative = file_storage.commit(tmp, notebook_id, ext)
    except Exception:
        file_storage.discard(tmp)
        raise

    doc = Document(
        filename=filename,
        file_path=relative,
        file_type=file_type,
        notebook_id=notebook_id,
        conversation_id=conversation_id,
        file_size=size,
        mime_type=MIME_TYPES[ext],
        sha256=digest,
        description=description,
        status=DocumentStatus.UPLOADED,
        file_data=raw_bytes,
    )
    try:
        repo.add(db, doc)
    except Exception:
        db.rollback()
        file_storage.delete(relative)       # never leave an orphan file behind
        raise

    pipeline.on_document_uploaded(db, doc)
    return doc


def list_documents(db: Session, user: User, **filters) -> tuple[list[Document], int]:
    """Only the user's own documents: scoped to a specific chat when conversation_id is given."""
    nb_id = filters.get("notebook_id")
    conv_id = filters.get("conversation_id")
    if nb_id is not None:
        get_owned_notebook_or_404(db, nb_id, user)
    if conv_id is not None:
        get_owned_conversation_in_notebook_or_404(db, conv_id, nb_id, user)
    return repo.list_documents(db, owner_id=user.id, **filters)


def _db_cache_path(doc: Document) -> Path:
    cache_dir = settings.temp_dir / "db_spreadsheets"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / f"doc_{doc.id}.{doc.file_type}"


def get_file_bytes(doc: Document) -> bytes:
    """Return raw file bytes directly from SQLite when stored in DB, or from disk otherwise."""
    data = getattr(doc, "file_data", None)
    if data is not None:
        return bytes(data)
    return get_file_path(doc).read_bytes()


def get_file_path(doc: Document) -> Path:
    if (doc.file_path or "").startswith("db://"):
        data = getattr(doc, "file_data", None)
        if data is None:
            raise NotFoundError("The stored database bytes for this spreadsheet are missing.")
        cached = _db_cache_path(doc)
        if not cached.is_file() or cached.stat().st_size != len(data):
            cached.write_bytes(bytes(data))
        return cached

    path = file_storage.resolve(doc.file_path)
    if not path.is_file():
        data = getattr(doc, "file_data", None)
        if data is not None:
            cached = _db_cache_path(doc)
            cached.write_bytes(bytes(data))
            return cached
        log.error("File missing on disk for document %s (%s)", doc.id, path)
        raise NotFoundError("The stored file for this document is missing on disk.")
    return path


def update_document(
    db: Session, doc: Document, filename: str | None, description, fields: set
) -> Document:
    """`doc` comes from the get_owned_document dependency (already ownership-checked)."""
    if filename:
        new_name = sanitize_filename(filename)
        if get_extension(new_name).lstrip(".") != doc.file_type:
            raise InvalidFileError(f"The file extension must remain '.{doc.file_type}'.")
        doc.filename = new_name
    if "description" in fields:
        doc.description = description
    db.commit()
    db.refresh(doc)
    return doc


def delete_document(db: Session, doc: Document) -> None:
    path = doc.file_path
    doc_id = doc.id
    doc_type = doc.file_type
    user_id = doc.notebook.user_id  # read before the row is gone
    repo.delete(db, doc)
    file_storage.delete(path)
    (settings.temp_dir / "db_spreadsheets" / f"doc_{doc_id}.{doc_type}").unlink(missing_ok=True)
    pipeline.on_document_deleted(doc, user_id)


def reindex_document(db: Session, doc: Document) -> Document:
    """Queue the document for RAG indexing again (e.g. after a failure, or for files
    uploaded before RAG was enabled)."""
    if is_spreadsheet(doc.file_type):
        raise ConflictError(
            "Excel and CSV files are saved directly in the database and do not enter the RAG system."
        )
    if not settings.rag_enabled:
        raise ConflictError("RAG indexing is disabled on this server (RAG_ENABLED=false).")
    get_file_path(doc)  # 404 if the stored file is gone
    pipeline.on_document_uploaded(db, doc)
    return doc


def purge_notebook_files(notebook_id: int, user_id: int | None = None) -> None:
    """Call this AFTER deleting a notebook. Your Notebook -> Document cascade
    removes the DB rows; this removes the files on disk (and the notebook's vectors)."""
    file_storage.delete_notebook_dir(notebook_id)
    if settings.rag_enabled and user_id is not None:
        from app.services import rag_service
        try:
            rag_service.remove_notebook(user_id, notebook_id)
        except Exception:
            log.exception("Could not remove the vectors of notebook %s", notebook_id)
