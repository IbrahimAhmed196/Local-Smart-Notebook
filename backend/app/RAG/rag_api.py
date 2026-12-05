"""
rag_api.py  --  FastAPI service for the RAG feature

Endpoints
    GET    /health                      status: chunks in DB, embedding model, Ollama reachable
    POST   /documents                   upload a file -> extract -> chunk -> embed -> store
    GET    /documents                   list indexed files for a user/conversation
    DELETE /documents/{file_id}         remove a file's chunks from the vector DB
    POST   /retrieve                    top-k relevant chunks only (no LLM)
    POST   /ask                         answer ONE question from the top 3 chunks
                                        ("I couldn't find this in your documents." if none are related)

Run (from this folder, with the backend venv):
    ..\\..\\.venv\\Scripts\\python.exe -m uvicorn rag_api:app --port 8001
Docs:
    http://127.0.0.1:8001/docs
"""

import os
import re
import sys
import threading
from contextlib import asynccontextmanager
from pathlib import Path

# The RAG modules use flat imports (from embed_nomic import ...), so make this folder importable.
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("PYTHONIOENCODING", "utf-8")

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

from embed_nomic import MODEL_NAME, PROJECT_ROOT, get_model  # noqa: E402
from vector_store import collection, delete_file, index_document  # noqa: E402
import retrieval  # noqa: E402
from retrieval import (  # noqa: E402
    DEFAULT_TOP_K,
    MIN_SCORE,
    NO_EVIDENCE_ANSWER,
    answer_question,
    retrieve,
    to_sources,
)

UPLOAD_DIR = PROJECT_ROOT / "data" / "uploads"
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".pptx", ".html", ".md"}

# Docling + Chroma writes are heavy; index one document at a time.
_index_lock = threading.Lock()


# ==========================================
# 1. APP
# ==========================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Load the embedding model once at startup instead of on the first request.
    get_model()
    yield


app = FastAPI(
    title="Local Smart Notebook - RAG API",
    description="Upload documents, retrieve relevant chunks, and answer questions grounded in them.",
    version="1.0.0",
    lifespan=lifespan,
)


# ==========================================
# 2. SCHEMAS
# ==========================================

class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, examples=["How many books can a student borrow?"])
    user_id: str = Field("u1", min_length=1)
    conversation_id: str = Field("c1", min_length=1)
    file_id: str | None = Field(None, description="Limit the search to one file.")
    top_k: int = Field(DEFAULT_TOP_K, ge=1, le=10)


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


def _ollama_ok() -> bool:
    import urllib.request
    try:
        with urllib.request.urlopen(f"{retrieval.OLLAMA_URL}/api/tags", timeout=3):
            return True
    except Exception:
        return False


# ==========================================
# 4. ENDPOINTS
# ==========================================

@app.get("/health", tags=["System"])
def health():
    return {
        "status": "ok",
        "chunks_in_db": collection.count(),
        "embedding_model": MODEL_NAME,
        "llm_model": retrieval.OLLAMA_MODEL,
        "ollama_reachable": _ollama_ok(),
    }


@app.post("/ask", response_model=AskResponse, tags=["RAG"])
def ask(req: AskRequest):
    """Answer one question using only the top-k (default 3) chunks."""
    try:
        answer, result = answer_question(
            req.question, req.user_id, req.conversation_id,
            file_id=req.file_id, top_k=req.top_k,
        )
    except RuntimeError as e:  # Ollama unreachable / model mismatch
        raise HTTPException(status_code=503, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    found = answer.strip() != NO_EVIDENCE_ANSWER
    return AskResponse(
        question=result.query,
        answer=answer,
        found=found,
        best_score=result.best_score,
        # no sources when the answer was not found
        sources=to_sources(result) if found else [],
    )


@app.post("/retrieve", response_model=RetrieveResponse, tags=["RAG"])
def retrieve_chunks(req: RetrieveRequest):
    """Return the most relevant chunks without calling the LLM."""
    try:
        result = retrieve(
            req.question, req.user_id, req.conversation_id,
            file_id=req.file_id, top_k=req.top_k, min_score=req.min_score,
        )
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return RetrieveResponse(
        question=result.query,
        has_evidence=result.has_evidence,
        best_score=result.best_score,
        sources=to_sources(result),
    )


@app.post("/documents", response_model=UploadResponse, status_code=201, tags=["Documents"])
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

    with _index_lock:
        try:
            from Extract_Chunking import process_document  # heavy (Docling): import lazily
            doc, _markdown, chunks = process_document(dest)
            if not chunks:
                raise HTTPException(status_code=422, detail="No text could be extracted from the file.")

            # Remove old chunks for this file first, so nothing stale is left behind.
            delete_file(user_id, conversation_id, file_id)
            index_document(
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

    stored = collection.get(where={"$and": [
        {"user_id": user_id}, {"conversation_id": conversation_id}, {"file_id": file_id},
    ]}, include=[])
    return UploadResponse(
        file_id=file_id,
        file_name=file_name,
        document_id=dest.stem,
        pages=len(doc.pages),
        chunks=len(stored["ids"]),
    )


@app.get("/documents", response_model=list[DocumentInfo], tags=["Documents"])
def list_documents(user_id: str = Query("u1"), conversation_id: str = Query("c1")):
    data = collection.get(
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


@app.delete("/documents/{file_id}", tags=["Documents"])
def remove_document(file_id: str, user_id: str = Query("u1"), conversation_id: str = Query("c1")):
    where = {"$and": [{"user_id": user_id}, {"conversation_id": conversation_id}, {"file_id": file_id}]}
    existing = collection.get(where=where, include=[])
    if not existing["ids"]:
        raise HTTPException(status_code=404, detail=f"File '{file_id}' not found.")
    delete_file(user_id, conversation_id, file_id)
    return {"deleted_chunks": len(existing["ids"]), "file_id": file_id}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8001)
