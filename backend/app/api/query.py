"""Direct RAG endpoints: ask a question or retrieve chunks filtered by user_id and file_id."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.exceptions import NotFoundError
from app.database.database import get_db
from app.database.models import Document, Notebook, User
from app.llm.ollama_client import LlmChatError
from app.schemas.chat import SourceCitation
from app.services import chat_service, rag_service

router = APIRouter(prefix="/query", tags=["Query"])


class RagQueryRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    question: str = Field(..., min_length=1, max_length=10000)
    file_id: int | None = Field(
        default=None,
        validation_alias=AliasChoices("file_id", "document_id"),
        description="Document/file ID owned by the current user.",
    )
    notebook_id: int | None = Field(
        default=None,
        description="Optional notebook ID when searching across all files in a notebook.",
    )
    top_k: int = Field(default=3, ge=1, le=10)

    @field_validator("question")
    @classmethod
    def question_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Question must not be blank.")
        return v


class RagAskOut(BaseModel):
    question: str
    answer: str
    found: bool
    best_score: float
    sources: list[str] = Field(default_factory=list)
    citations: list[SourceCitation] = Field(default_factory=list)


class RagRetrieveOut(BaseModel):
    question: str
    has_evidence: bool
    best_score: float
    citations: list[SourceCitation] = Field(default_factory=list)


def _resolve_scope(
    db: Session, user: User, file_id: int | None, notebook_id: int | None
) -> tuple[int | None, int | None]:
    """Verify ownership of file_id / notebook_id and return (notebook_id, file_id)."""
    if file_id is not None:
        doc = db.get(Document, file_id)
        if doc is None or doc.notebook.user_id != user.id:
            raise NotFoundError("Document not found.")
        if notebook_id is not None and doc.notebook_id != notebook_id:
            raise NotFoundError("Document not found in this notebook.")
        return doc.notebook_id, doc.id

    if notebook_id is not None:
        nb = db.get(Notebook, notebook_id)
        if nb is None or nb.user_id != user.id:
            raise NotFoundError("Notebook not found.")
        return nb.id, None

    return None, None


@router.post("/ask", response_model=RagAskOut, summary="Answer one question from top-3 RAG chunks")
def rag_ask(
    req: RagQueryRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    nb_id, doc_id = _resolve_scope(db, current_user, req.file_id, req.notebook_id)
    if nb_id is not None:
        rag_service.ensure_indexed(db, current_user.id, nb_id, doc_id)

    result = rag_service.retrieve(
        req.question,
        user_id=current_user.id,
        notebook_id=nb_id,
        document_id=doc_id,
        top_k=req.top_k,
    )
    no_ev = rag_service.no_evidence_answer()
    if not result.has_evidence:
        return RagAskOut(
            question=result.query,
            answer=no_ev,
            found=False,
            best_score=result.best_score,
        )

    prompt = rag_service.build_messages(result)
    if prompt is None:
        return RagAskOut(
            question=result.query,
            answer=no_ev,
            found=False,
            best_score=result.best_score,
        )

    try:
        raw = chat_service.get_chat_client().chat(
            prompt,
            temperature=settings.rag_temperature,
            num_ctx=settings.chat_num_ctx,
        )
    except LlmChatError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    answer = (raw or "").strip() or no_ev
    found = answer != no_ev
    cites = rag_service.citations(result) if found else []
    sources = list(dict.fromkeys(c["filename"] for c in cites))
    return RagAskOut(
        question=result.query,
        answer=answer,
        found=found,
        best_score=result.best_score,
        sources=sources,
        citations=cites,
    )


@router.post("/retrieve", response_model=RagRetrieveOut, summary="Retrieve top-k chunks only")
def rag_retrieve(
    req: RagQueryRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    nb_id, doc_id = _resolve_scope(db, current_user, req.file_id, req.notebook_id)
    if nb_id is not None:
        rag_service.ensure_indexed(db, current_user.id, nb_id, doc_id)

    result = rag_service.retrieve(
        req.question,
        user_id=current_user.id,
        notebook_id=nb_id,
        document_id=doc_id,
        top_k=req.top_k,
    )
    return RagRetrieveOut(
        question=result.query,
        has_evidence=result.has_evidence,
        best_score=result.best_score,
        citations=rag_service.citations(result),
    )
