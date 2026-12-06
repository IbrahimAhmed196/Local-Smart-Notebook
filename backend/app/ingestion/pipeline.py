"""Document lifecycle hooks for the ingestion pipeline.

With RAG enabled (settings.rag_enabled), an uploaded document is directly sent
through extraction -> chunking -> embedding -> ChromaDB (or queued in background
when settings.rag_index_inline is False), and a deleted document's chunks are
removed from ChromaDB. See app/services/rag_service.py.
"""
import logging

from app.core.config import settings
from app.database.models import Document

log = logging.getLogger(__name__)
NON_RAG_SPREADSHEET_TYPES = frozenset({"csv", "xlsx", "xlsm", "xls"})


def on_document_uploaded(db, document: Document) -> None:
    if (document.file_type or "").lower().lstrip(".") in NON_RAG_SPREADSHEET_TYPES:
        log.info(
            "Spreadsheet %s ('%s') stored directly in database (bypassing RAG)",
            document.id,
            document.filename,
        )
        return
    if not settings.rag_enabled:
        log.info("Document %s uploaded (RAG disabled, not indexed)", document.id)
        return
    from app.services import rag_service

    if settings.rag_index_inline:
        rag_service.index_document_sync(db, document)
    else:
        rag_service.mark_queued(db, document)
        rag_service.index_document_async(document.id)
        log.info("Document %s queued for RAG indexing", document.id)


def on_document_deleted(document: Document, user_id: int | None = None) -> None:
    if (document.file_type or "").lower().lstrip(".") in NON_RAG_SPREADSHEET_TYPES:
        return
    if not settings.rag_enabled or user_id is None:
        return
    from app.services import rag_service

    rag_service.remove_document(document, user_id)
    log.info("Document %s removed from the vector store", document.id)
