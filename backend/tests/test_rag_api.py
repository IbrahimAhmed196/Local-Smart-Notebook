"""
Integration tests for the RAG API (backend/app/api/rag_api.py).

They use the real embedding model, ChromaDB and Ollama, under a separate
test user/conversation, and clean up after themselves.

Run from the backend folder:
    .venv\\Scripts\\python.exe -m pytest tests/test_rag_api.py -v -s
"""

import shutil
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.api import rag_api  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SAMPLE_PDF = PROJECT_ROOT / "data" / "uploads" / "Local Smart Notebook project proposal (1).pdf"

USER, CONV, FILE_ID = "test_user", "test_conv", "test_file"
UPLOAD_NAME = "rag_api_test_library.pdf"   # separate name so the original upload is untouched
NOT_FOUND = rag_api.NO_EVIDENCE_ANSWER


@pytest.fixture(scope="module")
def client():
    with TestClient(rag_api.app) as c:   # runs lifespan -> loads embedding model
        yield c


@pytest.fixture(scope="module")
def indexed(client):
    """Upload the sample PDF once for the whole module, remove it at the end."""
    assert SAMPLE_PDF.exists(), f"Sample PDF missing: {SAMPLE_PDF}"
    with open(SAMPLE_PDF, "rb") as f:
        r = client.post(
            "/documents",
            files={"file": (UPLOAD_NAME, f, "application/pdf")},
            data={"user_id": USER, "conversation_id": CONV, "file_id": FILE_ID},
        )
    assert r.status_code == 201, r.text
    yield r.json()

    client.delete(f"/documents/{FILE_ID}", params={"user_id": USER, "conversation_id": CONV})
    stem = Path(UPLOAD_NAME).stem
    (PROJECT_ROOT / "data" / "uploads" / UPLOAD_NAME).unlink(missing_ok=True)
    shutil.rmtree(PROJECT_ROOT / "data" / "processed" / stem, ignore_errors=True)
    shutil.rmtree(PROJECT_ROOT / "data" / "embeddings" / stem, ignore_errors=True)


def _ask(client, question, **extra):
    body = {"question": question, "user_id": USER, "conversation_id": CONV, **extra}
    r = client.post("/ask", json=body)
    assert r.status_code == 200, r.text
    return r.json()


# ---------- system ----------

def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["ollama_reachable"] is True, "Ollama must be running for /ask tests"


# ---------- documents ----------

def test_upload(indexed):
    assert indexed["file_id"] == FILE_ID
    assert indexed["pages"] == 3
    assert indexed["chunks"] > 0


def test_list_documents(client, indexed):
    r = client.get("/documents", params={"user_id": USER, "conversation_id": CONV})
    assert r.status_code == 200
    docs = r.json()
    assert [d["file_id"] for d in docs] == [FILE_ID]
    assert docs[0]["chunks"] == indexed["chunks"]


def test_reupload_replaces_chunks(client, indexed):
    """Uploading the same file_id again must not duplicate or leave stale chunks."""
    with open(SAMPLE_PDF, "rb") as f:
        r = client.post(
            "/documents",
            files={"file": (UPLOAD_NAME, f, "application/pdf")},
            data={"user_id": USER, "conversation_id": CONV, "file_id": FILE_ID},
        )
    assert r.status_code == 201, r.text
    assert r.json()["chunks"] == indexed["chunks"]


def test_upload_rejects_bad_extension(client):
    r = client.post(
        "/documents",
        files={"file": ("evil.exe", b"MZ", "application/octet-stream")},
        data={"user_id": USER, "conversation_id": CONV, "file_id": "bad"},
    )
    assert r.status_code == 400


def test_delete_unknown_file(client):
    r = client.delete("/documents/does_not_exist", params={"user_id": USER, "conversation_id": CONV})
    assert r.status_code == 404


# ---------- retrieve ----------

def test_retrieve_returns_top3(client, indexed):
    r = client.post("/retrieve", json={
        "question": "What is the overdue fine per book?",
        "user_id": USER, "conversation_id": CONV,
    })
    assert r.status_code == 200
    body = r.json()
    assert body["has_evidence"] is True
    assert 1 <= len(body["sources"]) <= 3
    assert "overdue fine" in body["sources"][0]["text"].lower()


def test_retrieve_is_isolated_per_user(client, indexed):
    r = client.post("/retrieve", json={
        "question": "What is the overdue fine per book?",
        "user_id": "someone_else", "conversation_id": CONV,
    })
    assert r.status_code == 200
    assert r.json()["has_evidence"] is False


# ---------- ask ----------

@pytest.mark.parametrize("question, must_contain", [
    ("How many books can a faculty member borrow?", ["ten", "10"]),
    ("What is the overdue fine per book?", ["2 credits", "two credits"]),
    ("How far in advance must a group study room be reserved?", ["30 minutes", "seven days", "7 days"]),
])
def test_ask_answers_from_documents(client, indexed, question, must_contain):
    body = _ask(client, question)
    print(f"\nQ: {question}\nA: {body['answer']}")
    assert body["found"] is True
    assert 1 <= len(body["sources"]) <= 3
    assert any(s.lower() in body["answer"].lower() for s in must_contain)


@pytest.mark.parametrize("question", [
    "What is the recipe for chocolate cake?",
    "What is the capital of France?",
    "Who won the 2022 World Cup?",
])
def test_ask_not_found(client, indexed, question):
    body = _ask(client, question)
    assert body["found"] is False
    assert body["answer"] == NOT_FOUND
    assert body["sources"] == []


def test_ask_validation(client):
    assert client.post("/ask", json={"question": ""}).status_code == 422
    assert client.post("/ask", json={"question": "x", "top_k": 0}).status_code == 422
    assert client.post("/ask", json={}).status_code == 422
