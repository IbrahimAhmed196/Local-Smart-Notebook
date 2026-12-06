"""
rag_api.py  --  FastAPI router & standalone service for the RAG feature (backend/app/api/rag_api.py)

Mounted in app/main.py under `/rag`:
    GET    /rag/health                  status: chunks in DB, embedding model, Ollama reachable
    POST   /rag/documents               upload a file -> extract -> chunk -> embed -> store
    GET    /rag/documents               list indexed files for a user/conversation
    DELETE /rag/documents/{file_id}     remove a file's chunks from the vector DB
    POST   /rag/retrieve                top-k relevant chunks only (no LLM)
    POST   /rag/ask                     answer ONE question from the top 3 chunks
                                        ("I couldn't find this in your documents." if none are related)

Can also run standalone (from the backend folder):
    .venv\\Scripts\\python.exe -m uvicorn app.api.rag_api:app --port 8001
"""

import os
import re
import sys
import threading
import urllib.request
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

RAG_DIR = Path(__file__).resolve().parents[1] / "RAG"
PROJECT_ROOT = Path(__file__).resolve().parents[3]
UPLOAD_DIR = PROJECT_ROOT / "data" / "uploads"
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".pptx", ".html", ".md"}

DEFAULT_TOP_K = 3
MIN_SCORE = 0.6
NO_EVIDENCE_ANSWER = "I couldn't find this in your documents."

os.environ.setdefault("PYTHONIOENCODING", "utf-8")

# Docling + Chroma writes are heavy; index one document at a time.
_index_lock = threading.Lock()
_import_lock = threading.Lock()
_rag_mods: dict = {}


def _rag() -> dict:
    """Lazily import the flat-import modules inside backend/app/RAG."""
    if _rag_mods:
        return _rag_mods
    with _import_lock:
        if not _rag_mods:
            if str(RAG_DIR) not in sys.path:
                sys.path.insert(0, str(RAG_DIR))
            import embed_nomic  # noqa: E402
            import retrieval  # noqa: E402
            import vector_store  # noqa: E402

            _rag_mods.update(
                embed_nomic=embed_nomic,
                retrieval=retrieval,
                vector_store=vector_store,
            )
    return _rag_mods


# ==========================================
# 1. ROUTER + STANDALONE APP
# ==========================================

router = APIRouter(tags=["RAG API"])


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Preload the embedding model when running rag_api standalone.
    _rag()["embed_nomic"].get_model()
    yield


# ==========================================
# 2. SCHEMAS
# ==========================================

class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, examples=["How many books can a student borrow?"])
    user_id: str = Field("u1", min_length=1)
    conversation_id: str = Field("c1", min_length=1)
    file_id: str | None = Field(None, description="Limit the search to one file.")
    file_ids: list[str] | None = Field(None, description="Limit the search to multiple files.")
    top_k: int = Field(DEFAULT_TOP_K, ge=1, le=10)

    def normalized_target_ids(self) -> list[str]:
        if self.file_ids:
            return [str(fid) for fid in self.file_ids if fid and str(fid) != "all"]
        if self.file_id and str(self.file_id) != "all":
            return [str(self.file_id)]
        return []


class RetrieveRequest(AskRequest):
    min_score: float = Field(MIN_SCORE, ge=0.0, le=1.0)


class Source(BaseModel):
    n: int
    chunk_id: str
    file_id: str
    file_name: str
    page_number: int
    section: str | None = None
    headings: list = []
    score: float
    text: str


class AskResponse(BaseModel):
    question: str
    answer: str
    found: bool
    best_score: float
    sources: list[Source]


class RetrieveResponse(BaseModel):
    question: str
    has_evidence: bool
    best_score: float
    sources: list[Source]


class DocumentInfo(BaseModel):
    file_id: str
    file_name: str
    chunks: int


class UploadResponse(DocumentInfo):
    document_id: str
    pages: int


# ==========================================
# 3. HELPERS
# ==========================================

def _safe_filename(name: str) -> str:
    """Keep only the base name and drop characters that are unsafe on Windows."""
    name = Path(name or "").name
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    return name


def _ollama_ok(ollama_url: str) -> bool:
    try:
        with urllib.request.urlopen(f"{ollama_url}/api/tags", timeout=3):
            return True
    except Exception:
        return False


# ==========================================
# 4. ENDPOINTS
# ==========================================

@router.get("/health")
def health():
    mods = _rag()
    ret = mods["retrieval"]
    vs = mods["vector_store"]
    en = mods["embed_nomic"]
    return {
        "status": "ok",
        "chunks_in_db": vs.collection.count(),
        "embedding_model": en.MODEL_NAME,
        "llm_model": ret.OLLAMA_MODEL,
        "ollama_reachable": _ollama_ok(ret.OLLAMA_URL),
    }


@router.post("/ask", response_model=AskResponse)
def ask(req: AskRequest):
    """Answer one question using only the top-k (default 3) chunks."""
    ret = _rag()["retrieval"]
    target_ids = req.normalized_target_ids()
    try:
        answer, result = ret.answer_question(
            req.question,
            req.user_id,
            req.conversation_id,
            file_ids=target_ids or None,
            top_k=req.top_k,
        )
    except RuntimeError as e:  # Ollama unreachable / model mismatch
        raise HTTPException(status_code=503, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    found = answer.strip() != ret.NO_EVIDENCE_ANSWER
    return AskResponse(
        question=result.query,
        answer=answer,
        found=found,
        best_score=result.best_score,
        sources=ret.to_sources(result) if found else [],
    )


@router.post("/retrieve", response_model=RetrieveResponse)
def retrieve_chunks(req: RetrieveRequest):
    """Return the most relevant chunks without calling the LLM."""
    ret = _rag()["retrieval"]
    target_ids = req.normalized_target_ids()
    try:
        result = ret.retrieve(
            req.question,
            req.user_id,
            req.conversation_id,
            file_ids=target_ids or None,
            top_k=req.top_k,
            min_score=req.min_score,
        )
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return RetrieveResponse(
        question=result.query,
        has_evidence=result.has_evidence,
        best_score=result.best_score,
        sources=ret.to_sources(result),
    )


@router.post("/documents", response_model=UploadResponse, status_code=201)
def upload_document(
    file: UploadFile = File(...),
    user_id: str = Form("u1"),
    conversation_id: str = Form("c1"),
    file_id: str = Form(..., min_length=1),
):
    """Upload a file and index it (extract -> chunk -> embed -> store).
    Re-uploading the same file_id replaces its old chunks."""
    file_name = _safe_filename(file.filename)
    ext = Path(file_name).suffix.lower()
    if not file_name or ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}",
        )

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    dest = UPLOAD_DIR / file_name
    with open(dest, "wb") as out:
        while chunk := file.file.read(1024 * 1024):
            out.write(chunk)

    vs = _rag()["vector_store"]
    with _index_lock:
        try:
            if str(RAG_DIR) not in sys.path:
                sys.path.insert(0, str(RAG_DIR))
            from Extract_Chunking import process_document  # heavy (Docling): import lazily

            doc, _markdown, chunks = process_document(dest)
            if not chunks:
                raise HTTPException(status_code=422, detail="No text could be extracted from the file.")

            # Remove old chunks for this file first, so nothing stale is left behind.
            vs.delete_file(user_id, conversation_id, file_id)
            vs.index_document(
                user_id=user_id,
                conversation_id=conversation_id,
                file_id=file_id,
                file_name=file_name,
                document_id=dest.stem,
                overwrite=True,
            )
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Indexing failed: {e}")

    stored = vs.collection.get(
        where={
            "$and": [
                {"user_id": user_id},
                {"conversation_id": conversation_id},
                {"file_id": file_id},
            ]
        },
        include=[],
    )
    return UploadResponse(
        file_id=file_id,
        file_name=file_name,
        document_id=dest.stem,
        pages=len(doc.pages),
        chunks=len(stored["ids"]),
    )


@router.get("/documents", response_model=list[DocumentInfo])
def list_documents(user_id: str = Query("u1"), conversation_id: str = Query("c1")):
    vs = _rag()["vector_store"]
    data = vs.collection.get(
        where={"$and": [{"user_id": user_id}, {"conversation_id": conversation_id}]},
        include=["metadatas"],
    )
    files: dict[str, DocumentInfo] = {}
    for meta in data["metadatas"]:
        fid = meta.get("file_id", "")
        if fid not in files:
            files[fid] = DocumentInfo(file_id=fid, file_name=meta.get("file_name", ""), chunks=0)
        files[fid].chunks += 1
    return list(files.values())


@router.delete("/documents/{file_id}")
def remove_document(file_id: str, user_id: str = Query("u1"), conversation_id: str = Query("c1")):
    vs = _rag()["vector_store"]
    where = {"$and": [{"user_id": user_id}, {"conversation_id": conversation_id}, {"file_id": file_id}]}
    existing = vs.collection.get(where=where, include=[])
    if not existing["ids"]:
        raise HTTPException(status_code=404, detail=f"File '{file_id}' not found.")
    vs.delete_file(user_id, conversation_id, file_id)
    return {"deleted_chunks": len(existing["ids"]), "file_id": file_id}


app = FastAPI(
    title="Local Smart Notebook - RAG API",
    description="Upload documents, retrieve relevant chunks, and answer questions grounded in them.",
    version="1.0.0",
    lifespan=lifespan,
)
app.include_router(router)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8001)
