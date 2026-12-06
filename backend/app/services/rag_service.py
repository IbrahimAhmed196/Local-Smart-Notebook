"""Bridge between the notebook backend and the RAG pipeline in app/RAG.

Upload  -> index_document_sync(db, doc) (or index_document_async when rag_index_inline=False):
           extract -> chunk -> embed -> ChromaDB
           (Document.status goes PROCESSING -> COMPLETED / FAILED)
Delete  -> remove_document(doc, user_id): its chunks are removed from ChromaDB
Ask     -> retrieve(...) + build_messages(...): top-k chunks filtered by user_id
           and file_id (and notebook_id), plus citations with the exact passages.

Scope of every chunk in ChromaDB:
    user_id         = notebook owner (User.id)
    conversation_id = notebook id    (Notebook.id)
    file_id         = document id    (Document.id)

The RAG modules use flat imports (from embed_nomic import ...) and load heavy
models, so they are imported lazily on first use.
"""
from __future__ import annotations

import logging
import os
import shutil
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.models import Document, DocumentStatus

log = logging.getLogger(__name__)

RAG_DIR = Path(__file__).resolve().parents[1] / "RAG"

# Serialize Docling + embedding + Chroma writes so concurrent uploads don't collide.
_index_lock = threading.Lock()
_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="rag-index")
_import_lock = threading.Lock()
_modules: dict = {}


# ---- lazy imports --------------------------------------------------------------------

def _rag():
    """Import the RAG modules once (thread-safe) and return them as a dict."""
    if "retrieval" in _modules and "vector_store" in _modules:
        return _modules
    with _import_lock:
        if "retrieval" not in _modules or "vector_store" not in _modules:
            os.environ.setdefault("PYTHONIOENCODING", "utf-8")
            if str(RAG_DIR) not in sys.path:
                sys.path.insert(0, str(RAG_DIR))
            import retrieval  # noqa: E402  (also imports embed_nomic + vector_store)
            import vector_store  # noqa: E402

            _modules.update(retrieval=retrieval, vector_store=vector_store)
    return _modules


def _extractor():
    with _import_lock:
        if "extract" not in _modules:
            os.environ.setdefault("PYTHONIOENCODING", "utf-8")
            if str(RAG_DIR) not in sys.path:
                sys.path.insert(0, str(RAG_DIR))
            import Extract_Chunking  # noqa: E402  (imports Docling: slow)

            _modules["extract"] = Extract_Chunking
    return _modules["extract"]


def scope(
    user_id: int,
    notebook_id: int | None = None,
    conversation_id: int | None = None,
) -> tuple[str, str | None]:
    """Chat-owned documents use `chat_<conversation_id>` so vectors are strictly
    isolated per chat and never shared across chats in the same notebook."""
    if conversation_id is not None:
        return str(user_id), f"chat_{conversation_id}"
    return str(user_id), (str(notebook_id) if notebook_id is not None else None)


# ---- indexing ------------------------------------------------------------------------

def mark_queued(db: Session, doc: Document) -> None:
    doc.status = DocumentStatus.QUEUED
    doc.error = None
    db.commit()
    db.refresh(doc)


def index_document_async(document_id: int) -> None:
    _executor.submit(_index_job, document_id)


def _set_status(db: Session, doc: Document, status: str, error: str | None = None) -> None:
    doc.status = status
    doc.error = error
    db.commit()
    db.refresh(doc)


def _prepare_source(path: Path, file_type: str) -> tuple[Path, Path | None]:
    """Docling has no plain-text reader: give .txt files to it as Markdown.
    Returns (path to process, temp copy to delete afterwards or None)."""
    if file_type != "txt":
        return path, None
    tmp_dir = settings.temp_dir / "rag"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    md = tmp_dir / f"{path.stem}.md"
    md.write_text(path.read_text(encoding="utf-8", errors="replace"), encoding="utf-8")
    return md, md


NON_RAG_TYPES = ("csv", "xlsx", "xlsm", "xls")


def index_document_sync(db: Session, doc: Document) -> Document:
    """Directly extract -> chunk -> embed -> store in ChromaDB during upload."""
    if (doc.file_type or "").lower().lstrip(".") in NON_RAG_TYPES:
        return doc
    from app.services import file_storage

    with _index_lock:
        _set_status(db, doc, DocumentStatus.PROCESSING, None)
        user_id = doc.notebook.user_id
        notebook_id = doc.notebook_id
        conversation_id = doc.conversation_id
        source = file_storage.resolve(doc.file_path)
        tmp = None
        try:
            source, tmp = _prepare_source(source, doc.file_type)
            n_chunks = index_file(
                source,
                user_id,
                notebook_id,
                doc.id,
                doc.filename,
                conversation_id=conversation_id,
            )
            _set_status(db, doc, DocumentStatus.COMPLETED, None)
            log.info("Document %s ('%s') indexed into ChromaDB (%s chunks)", doc.id, doc.filename, n_chunks)
        except Exception as exc:
            log.exception("Indexing document %s failed", doc.id)
            db.rollback()
            _set_status(db, doc, DocumentStatus.FAILED, f"Indexing failed: {exc}"[:1000])
        finally:
            if tmp:
                tmp.unlink(missing_ok=True)
    return doc


def _index_job(document_id: int) -> None:
    from app.database.database import SessionLocal

    db = SessionLocal()
    try:
        doc = db.get(Document, document_id)
        if doc is None:
            return
        index_document_sync(db, doc)
    finally:
        db.close()


def recover_interrupted_documents() -> None:
    """Reset any documents left in PROCESSING/QUEUED after an unexpected server restart
    back to UPLOADED so they are automatically indexed when queried in any chat."""
    from app.database.database import SessionLocal

    db = SessionLocal()
    try:
        stuck = list(
            db.scalars(
                select(Document).where(
                    Document.status.in_([DocumentStatus.PROCESSING, DocumentStatus.QUEUED])
                )
            )
        )
        for doc in stuck:
            doc.status = DocumentStatus.UPLOADED
            doc.error = None
        if stuck:
            db.commit()
            log.info("Reset %s interrupted document(s) to UPLOADED for RAG indexing", len(stuck))
    except Exception:
        db.rollback()
        log.exception("Could not reset interrupted documents on startup")
    finally:
        db.close()


def ensure_indexed(
    db: Session,
    user_id: int,
    notebook_id: int,
    document_id: int | None = None,
    document_ids: list[int] | None = None,
    conversation_id: int | None = None,
) -> None:
    """Ensure every target RAG document in this chat (or notebook) is indexed in ChromaDB."""
    stmt = select(Document).where(
        Document.notebook_id == notebook_id,
        Document.status == DocumentStatus.UPLOADED,
        Document.file_type.notin_(NON_RAG_TYPES),
    )
    if conversation_id is not None:
        stmt = stmt.where(Document.conversation_id == conversation_id)
    if document_ids:
        stmt = stmt.where(Document.id.in_(document_ids))
    elif document_id is not None:
        stmt = stmt.where(Document.id == document_id)
    unindexed = list(db.scalars(stmt))
    for doc in unindexed:
        log.info("Auto-indexing document %s ('%s')", doc.id, doc.filename)
        index_document_sync(db, doc)


def index_file(
    path: Path,
    user_id: int,
    notebook_id: int,
    document_id: int,
    filename: str,
    conversation_id: int | None = None,
) -> int:
    """Extract -> chunk -> embed -> store. Replaces any old chunks of this document.
    Returns the number of stored chunks."""
    extract = _extractor()
    rag = _rag()
    vs = rag["vector_store"]

    _doc, _markdown, chunks = extract.process_document(path)
    if not chunks:
        raise ValueError("No text could be extracted from the file.")

    uid, scope_key = scope(user_id, notebook_id, conversation_id)
    vs.delete_file(uid, scope_key, str(document_id))  # never leave stale chunks behind
    vs.index_document(
        user_id=uid,
        conversation_id=scope_key,
        file_id=str(document_id),
        file_name=filename,
        document_id=path.stem,
        overwrite=True,
    )
    return count_chunks(user_id, notebook_id, document_id, conversation_id=conversation_id)


def count_chunks(
    user_id: int,
    notebook_id: int,
    document_id: int,
    conversation_id: int | None = None,
) -> int:
    vs = _rag()["vector_store"]
    uid, scope_key = scope(user_id, notebook_id, conversation_id)
    got = vs.collection.get(
        where={"$and": [{"user_id": uid}, {"conversation_id": scope_key}, {"file_id": str(document_id)}]},
        include=[],
    )
    return len(got["ids"])


def remove_vectors(
    user_id: int,
    notebook_id: int,
    document_id: int,
    conversation_id: int | None = None,
) -> None:
    vs = _rag()["vector_store"]
    uid, scope_key = scope(user_id, notebook_id, conversation_id)
    vs.delete_file(uid, scope_key, str(document_id))


def remove_conversation(user_id: int, conversation_id: int) -> None:
    vs = _rag()["vector_store"]
    uid, scope_key = scope(user_id, conversation_id=conversation_id)
    vs.collection.delete(where={"$and": [{"user_id": uid}, {"conversation_id": scope_key}]})


def remove_notebook(user_id: int, notebook_id: int) -> None:
    vs = _rag()["vector_store"]
    uid = str(user_id)
    vs.collection.delete(where={"$and": [{"user_id": uid}, {"conversation_id": str(notebook_id)}]})


def remove_document(doc: Document, user_id: int) -> None:
    """Delete the document's chunks and its intermediate files (processed/, embeddings/)."""
    try:
        remove_vectors(user_id, doc.notebook_id, doc.id, conversation_id=doc.conversation_id)
    except Exception:
        log.exception("Could not remove vectors of document %s", doc.id)
    stem = Path(doc.file_path).stem
    for sub in ("processed", "embeddings"):
        shutil.rmtree(settings.data_dir / sub / stem, ignore_errors=True)


# ---- retrieval -----------------------------------------------------------------------

def retrieve(
    question: str,
    user_id: int,
    notebook_id: int | None = None,
    conversation_id: int | None = None,
    document_id: int | None = None,
    document_ids: list[int | str] | None = None,
    top_k: int | None = None,
):
    """Retrieve top-k chunks filtered by user_id and chat scope (`chat_<conversation_id>`)
    plus optional file_id / file_ids."""
    rag = _rag()
    uid, scope_key = scope(user_id, notebook_id, conversation_id)
    fids = [str(d) for d in document_ids] if document_ids else None
    return rag["retrieval"].retrieve(
        question,
        user_id=uid,
        conversation_id=scope_key,
        file_id=str(document_id) if document_id is not None else None,
        file_ids=fids,
        top_k=top_k or settings.rag_top_k,
    )


def no_evidence_answer() -> str:
    return _rag()["retrieval"].NO_EVIDENCE_ANSWER


def build_messages(result) -> list[dict] | None:
    """Grounded chat messages, or None when nothing relevant was found."""
    return _rag()["retrieval"].build_prompt(result)


def citations(result) -> list[dict]:
    """The parts of the files the answer was generated from (for the UI)."""
    return [
        {
            "n": i,
            "chunk_id": c.chunk_id or None,
            "document_id": int(c.file_id) if str(c.file_id).isdigit() else None,
            "filename": c.file_name,
            "page": c.page_number if c.page_number and c.page_number > 0 else None,
            "section": " > ".join(c.headings) if c.headings else c.section,
            "score": round(float(c.score), 3),
            "text": c.text,
        }
        for i, c in enumerate(result.chunks, start=1)
    ]
