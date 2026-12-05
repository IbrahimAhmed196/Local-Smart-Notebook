"""Tests for the frontend-connected RAG flow:
upload -> chunk + embed + store in ChromaDB -> ask by user_id + file_id -> answer + file excerpt citations."""
from types import SimpleNamespace
import uuid

import chromadb
import numpy as np
import pytest

from app.core.config import settings
from app.services import chat_service, rag_service


# Deterministic 8-dim keyword vectors so real ChromaDB cosine search works fast & offline in unit tests.
KEYWORDS = ["borrow", "fine", "room", "hours", "python", "planet", "cake", "soccer"]


def _vec(text: str) -> np.ndarray:
    low = text.lower()
    v = np.array([1.0 if kw in low else 0.0 for kw in KEYWORDS], dtype=np.float32)
    norm = float(np.linalg.norm(v))
    if norm == 0.0:
        # orthogonal fallback vector that won't match any document keyword above MIN_SCORE (0.6)
        v = np.array([0.05] * len(KEYWORDS), dtype=np.float32)
        v /= float(np.linalg.norm(v))
        return v
    return v / norm


@pytest.fixture()
def rag_env(monkeypatch, tmp_path):
    """Enable RAG against an isolated in-memory ChromaDB collection + fast chunk/embed stubs."""
    monkeypatch.setattr(settings, "rag_enabled", True)
    monkeypatch.setattr(settings, "rag_index_inline", True)

    mods = rag_service._rag()
    vs = mods["vector_store"]
    ret = mods["retrieval"]

    ephemeral = chromadb.EphemeralClient()
    col = ephemeral.get_or_create_collection(
        name=f"test_notebook_chunks_{uuid.uuid4().hex}",
        embedding_function=None,
        metadata={"hnsw:space": "cosine"},
    )
    monkeypatch.setattr(vs, "collection", col)
    monkeypatch.setattr(ret, "collection", col)
    monkeypatch.setattr(ret, "embed_query", _vec)

    def fake_index_file(path, user_id, notebook_id, document_id, filename):
        raw = path.read_text(encoding="utf-8", errors="replace").strip()
        paragraphs = [p.strip() for p in raw.split("\n\n") if p.strip()] or [raw]
        chunks = [
            {
                "chunk_id": f"doc{document_id}_c{i}",
                "document_id": path.stem,
                "chunk_index": i,
                "text": p,
                "raw_text": p,
                "page_numbers": [i + 1],
                "headings": [f"Section {i + 1}"],
                "section": f"Section {i + 1}",
                "captions": [],
            }
            for i, p in enumerate(paragraphs)
        ]
        embeddings = np.stack([_vec(c["text"]) for c in chunks])
        uid, nb = rag_service.scope(user_id, notebook_id)
        vs.delete_file(uid, nb, str(document_id))
        vs.store_chunks(
            user_id=uid,
            conversation_id=nb,
            file_id=str(document_id),
            file_name=filename,
            chunks=chunks,
            embeddings=embeddings,
        )
        return len(chunks)

    monkeypatch.setattr(rag_service, "index_file", fake_index_file)

    calls = []

    class FakeRagLlm:
        def __init__(self):
            self.next_answer = None

        def chat(self, messages, temperature=0.0, num_ctx=None):
            calls.append(messages)
            if self.next_answer is not None:
                return self.next_answer
            return "Students may borrow up to five books [1]."

    llm = FakeRagLlm()
    monkeypatch.setattr(chat_service, "get_chat_client", lambda: llm)
    return SimpleNamespace(collection=col, llm=llm, calls=calls)


def _upload_txt(client, headers, nb_id, name, text):
    r = client.post(
        "/documents",
        data={"notebook_id": nb_id},
        files={"file": (name, text.encode("utf-8"), "text/plain")},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_upload_indexes_into_chroma_and_chat_returns_answer_and_excerpt(
    client, auth, notebook_id, rag_env
):
    doc = _upload_txt(
        client,
        auth,
        notebook_id,
        "library_rules.txt",
        "All enrolled students may borrow up to five books at a time.\n\n"
        "The overdue fine is 2 credits per day.",
    )
    # 1) Directly chunked, embedded, and stored in ChromaDB on upload
    assert doc["status"] == "COMPLETED"
    assert rag_env.collection.count() == 2

    conv = client.post(
        "/conversations", json={"notebook_id": notebook_id, "title": "RAG chat"}, headers=auth
    ).json()

    # 2) Ask targeting this file_id -> returns answer + exact passage from the file
    r = client.post(
        f"/conversations/{conv['id']}/ask",
        json={"content": "How many books can a student borrow?", "document_id": doc["id"]},
        headers=auth,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["found"] is True
    assert "five books" in body["assistant_message"]["content"]
    assert body["sources"] == ["library_rules.txt"]
    assert len(body["citations"]) == 1
    cite = body["citations"][0]
    assert cite["document_id"] == doc["id"]
    assert cite["filename"] == "library_rules.txt"
    assert cite["page"] == 1
    assert cite["section"] == "Section 1"
    assert "borrow up to five books" in cite["text"]

    # 3) Reloading conversation history preserves the source excerpt on the stored message
    hist = client.get(f"/conversations/{conv['id']}", headers=auth).json()
    assistant_msgs = [m for m in hist["messages"] if m["sender"] == "assistant"]
    assert len(assistant_msgs) == 1
    assert len(assistant_msgs[0]["citations"]) == 1
    assert "borrow up to five books" in assistant_msgs[0]["citations"][0]["text"]


def test_unrelated_question_returns_not_found_without_calling_llm(
    client, auth, notebook_id, rag_env
):
    doc = _upload_txt(
        client, auth, notebook_id, "policy.txt", "Students may borrow up to five books."
    )
    conv = client.post(
        "/conversations", json={"notebook_id": notebook_id, "title": "Off-topic"}, headers=auth
    ).json()

    r = client.post(
        f"/conversations/{conv['id']}/ask",
        json={"content": "Who won the world cup?", "document_id": doc["id"]},
        headers=auth,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["found"] is False
    assert body["assistant_message"]["content"] == "I couldn't find this in your documents."
    assert body["citations"] == []
    assert body["sources"] == []
    assert rag_env.calls == []  # LLM never called when no related chunks exist


def test_retrieval_filters_by_file_id_and_user_id(
    client, login, make_notebook, rag_env
):
    alice = login("alice_rag@example.com")
    bob = login("bob_rag@example.com")
    alice_nb = make_notebook(alice, "Alice NB")
    bob_nb = make_notebook(bob, "Bob NB")

    doc_library = _upload_txt(
        client, alice, alice_nb, "library.txt", "Students may borrow up to five books."
    )
    doc_fines = _upload_txt(
        client, alice, alice_nb, "fines.txt", "The overdue fine is 2 credits per book."
    )
    _upload_txt(
        client, bob, bob_nb, "bob_secret.txt", "Bob secret borrow policy is twenty books."
    )

    conv = client.post(
        "/conversations", json={"notebook_id": alice_nb, "title": "Scoped"}, headers=alice
    ).json()

    # Asking about 'borrow' while scoping to doc_fines finds NO evidence in doc_fines
    r_wrong_file = client.post(
        f"/conversations/{conv['id']}/ask",
        json={"content": "How many books can I borrow?", "document_id": doc_fines["id"]},
        headers=alice,
    ).json()
    assert r_wrong_file["found"] is False
    assert r_wrong_file["assistant_message"]["content"] == "I couldn't find this in your documents."

    # Asking the same question scoped to doc_library finds Alice's library.txt (never Bob's!)
    r_right_file = client.post(
        f"/conversations/{conv['id']}/ask",
        json={"content": "How many books can I borrow?", "document_id": doc_library["id"]},
        headers=alice,
    ).json()
    assert r_right_file["found"] is True
    assert [c["filename"] for c in r_right_file["citations"]] == ["library.txt"]

    # Bob cannot query Alice's file_id via /query/ask or /conversations/{id}/ask
    r_cross = client.post(
        "/query/ask",
        json={"question": "borrow?", "file_id": doc_library["id"]},
        headers=bob,
    )
    assert r_cross.status_code == 404


def test_direct_query_endpoint_and_delete_removes_vectors(
    client, auth, notebook_id, rag_env
):
    doc = _upload_txt(
        client, auth, notebook_id, "rooms.txt", "Reserve a study room 30 minutes ahead."
    )
    rag_env.llm.next_answer = "Reserve a study room 30 minutes ahead [1]."

    r = client.post(
        "/query/ask",
        json={"question": "When to reserve a study room?", "file_id": doc["id"]},
        headers=auth,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["found"] is True
    assert body["citations"][0]["document_id"] == doc["id"]
    assert "study room 30 minutes" in body["citations"][0]["text"]

    # Delete document -> vectors removed from ChromaDB
    del_res = client.delete(f"/documents/{doc['id']}", headers=auth)
    assert del_res.status_code == 204
    assert rag_env.collection.count() == 0
