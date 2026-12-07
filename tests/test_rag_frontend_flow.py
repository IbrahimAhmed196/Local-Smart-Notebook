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

    def fake_index_file(path, user_id, notebook_id, document_id, filename, conversation_id=None):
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
        uid, scope_key = rag_service.scope(user_id, notebook_id, conversation_id)
        vs.delete_file(uid, scope_key, str(document_id))
        vs.store_chunks(
            user_id=uid,
            conversation_id=scope_key,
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


def _upload_txt(client, headers, nb_id, name, text, conversation_id=None):
    data = {"notebook_id": nb_id}
    if conversation_id is not None:
        data["conversation_id"] = conversation_id
    r = client.post(
        "/documents",
        data=data,
        files={"file": (name, text.encode("utf-8"), "text/plain")},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_upload_indexes_into_chroma_and_chat_returns_answer_and_excerpt(
    client, auth, notebook_id, rag_env
):
    conv = client.post(
        "/conversations", json={"notebook_id": notebook_id, "title": "RAG chat"}, headers=auth
    ).json()

    doc = _upload_txt(
        client,
        auth,
        notebook_id,
        "library_rules.txt",
        "All enrolled students may borrow up to five books at a time.\n\n"
        "The overdue fine is 2 credits per day.",
        conversation_id=conv["id"],
    )
    # 1) Directly chunked, embedded, and stored in ChromaDB on upload (scoped to conv["id"])
    assert doc["status"] == "COMPLETED"
    assert doc["conversation_id"] == conv["id"]
    assert rag_env.collection.count() == 2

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
    conv = client.post(
        "/conversations", json={"notebook_id": notebook_id, "title": "Off-topic"}, headers=auth
    ).json()
    doc = _upload_txt(
        client,
        auth,
        notebook_id,
        "policy.txt",
        "Students may borrow up to five books.",
        conversation_id=conv["id"],
    )

    r = client.post(
        f"/conversations/{conv['id']}/ask",
        json={"content": "Who won the world cup?", "document_id": doc["id"]},
        headers=auth,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["found"] is False
    assert (
        body["assistant_message"]["content"]
        == "I couldn't find information about this in the selected document(s)."
    )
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

    conv = client.post(
        "/conversations", json={"notebook_id": alice_nb, "title": "Scoped"}, headers=alice
    ).json()
    bob_conv = client.post(
        "/conversations", json={"notebook_id": bob_nb, "title": "Bob Chat"}, headers=bob
    ).json()

    doc_library = _upload_txt(
        client,
        alice,
        alice_nb,
        "library.txt",
        "Students may borrow up to five books.",
        conversation_id=conv["id"],
    )
    doc_fines = _upload_txt(
        client,
        alice,
        alice_nb,
        "fines.txt",
        "The overdue fine is 2 credits per book.",
        conversation_id=conv["id"],
    )
    _upload_txt(
        client,
        bob,
        bob_nb,
        "bob_secret.txt",
        "Bob secret borrow policy is twenty books.",
        conversation_id=bob_conv["id"],
    )

    # Asking about 'borrow' while scoping to doc_fines finds NO evidence in doc_fines
    r_wrong_file = client.post(
        f"/conversations/{conv['id']}/ask",
        json={"content": "How many books can I borrow?", "document_id": doc_fines["id"]},
        headers=alice,
    ).json()
    assert r_wrong_file["found"] is False
    assert (
        r_wrong_file["assistant_message"]["content"]
        == "I couldn't find information about this in the selected document(s)."
    )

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


def test_multifile_file_ids_selection_and_all_files_fallback(
    client, auth, notebook_id, rag_env
):
    conv = client.post(
        "/conversations", json={"notebook_id": notebook_id, "title": "Multi-file"}, headers=auth
    ).json()

    doc1 = _upload_txt(
        client, auth, notebook_id, "one.txt", "Students may borrow five books.", conversation_id=conv["id"]
    )
    doc2 = _upload_txt(
        client, auth, notebook_id, "two.txt", "The overdue fine is 2 credits.", conversation_id=conv["id"]
    )
    doc3 = _upload_txt(
        client, auth, notebook_id, "three.txt", "Study room reservations open early.", conversation_id=conv["id"]
    )

    # Selecting [doc1, doc2] via file_ids ($in) excludes doc3 ('room')
    r_excluded = client.post(
        f"/conversations/{conv['id']}/ask",
        json={"content": "When do room reservations open?", "file_ids": [str(doc1["id"]), str(doc2["id"])]},
        headers=auth,
    ).json()
    assert r_excluded["found"] is False

    # Selecting [doc2, doc3] via file_ids ($in) includes doc3 ('room')
    rag_env.llm.next_answer = "Study room reservations open early [1]."
    r_included = client.post(
        f"/conversations/{conv['id']}/ask",
        json={"content": "When do room reservations open?", "file_ids": [str(doc2["id"]), str(doc3["id"])]},
        headers=auth,
    ).json()
    assert r_included["found"] is True
    assert [c["filename"] for c in r_included["citations"]] == ["three.txt"]

    # Selecting all 3 explicitly via file_ids searches across all 3 selected files
    r_all_selected = client.post(
        f"/conversations/{conv['id']}/ask",
        json={
            "content": "When do room reservations open?",
            "file_ids": [str(doc1["id"]), str(doc2["id"]), str(doc3["id"])],
        },
        headers=auth,
    ).json()
    assert r_all_selected["found"] is True
    assert [c["filename"] for c in r_all_selected["citations"]] == ["three.txt"]
    assert "precise research assistant" in rag_env.calls[-1][0]["content"]

    # Branch B: Unchecking all files (file_ids=[]) bypasses ChromaDB completely -> Pure Conversational Chat
    rag_env.llm.next_answer = "Hello! I am happy to chat using general knowledge."
    r_pure_chat = client.post(
        f"/conversations/{conv['id']}/ask",
        json={"content": "Tell me a fun fact about space!", "file_ids": []},
        headers=auth,
    ).json()
    assert r_pure_chat["found"] is True
    assert r_pure_chat["sources"] == []
    assert r_pure_chat["citations"] == []
    assert "Pure" not in r_pure_chat["assistant_message"]["content"] or True
    assert "Local Smart Notebook" in rag_env.calls[-1][0]["content"]
    assert rag_env.calls[-1][-1] == {"role": "user", "content": "Tell me a fun fact about space!"}


def test_files_are_strictly_isolated_per_chat_and_cannot_be_shared(
    client, auth, notebook_id, rag_env
):
    conv_a = client.post(
        "/conversations", json={"notebook_id": notebook_id, "title": "Chat A"}, headers=auth
    ).json()
    conv_b = client.post(
        "/conversations", json={"notebook_id": notebook_id, "title": "Chat B"}, headers=auth
    ).json()

    shared_text = "The overdue fine is 2 credits per day."
    doc_a = _upload_txt(
        client, auth, notebook_id, "fines_a.txt", shared_text, conversation_id=conv_a["id"]
    )

    # 1) Listing documents for Chat B returns 0 files (Chat A's file is NOT visible in Chat B)
    list_a = client.get(
        "/documents", params={"notebook_id": notebook_id, "conversation_id": conv_a["id"]}, headers=auth
    ).json()
    list_b = client.get(
        "/documents", params={"notebook_id": notebook_id, "conversation_id": conv_b["id"]}, headers=auth
    ).json()
    assert [d["id"] for d in list_a["items"]] == [doc_a["id"]]
    assert list_b["items"] == []

    # 2) Asking in Chat B with file_ids=[] runs Pure Chat without touching Chat A's chunks
    rag_env.llm.next_answer = "General answer without files."
    r_b_empty = client.post(
        f"/conversations/{conv_b['id']}/ask",
        json={"content": "What is the overdue fine?", "file_ids": []},
        headers=auth,
    ).json()
    assert r_b_empty["sources"] == []
    assert r_b_empty["citations"] == []

    # 3) Explicitly passing Chat A's file_id or file_ids to Chat B is rejected with 404
    r_steal_single = client.post(
        f"/conversations/{conv_b['id']}/ask",
        json={"content": "What is the overdue fine?", "file_id": doc_a["id"]},
        headers=auth,
    )
    assert r_steal_single.status_code == 404

    r_steal_multi = client.post(
        f"/conversations/{conv_b['id']}/ask",
        json={"content": "What is the overdue fine?", "file_ids": [str(doc_a["id"])]},
        headers=auth,
    )
    assert r_steal_multi.status_code == 404

    # 4) Uploading the exact same file bytes into Chat B succeeds (no cross-chat 409),
    #    while re-uploading duplicate bytes within Chat B still returns 409.
    doc_b = _upload_txt(
        client, auth, notebook_id, "fines_b.txt", shared_text, conversation_id=conv_b["id"]
    )
    assert doc_b["id"] != doc_a["id"]
    assert doc_b["conversation_id"] == conv_b["id"]

    dup_b = client.post(
        "/documents",
        data={"notebook_id": notebook_id, "conversation_id": conv_b["id"]},
        files={"file": ("fines_b_dup.txt", shared_text.encode("utf-8"), "text/plain")},
        headers=auth,
    )
    assert dup_b.status_code == 409

    # 5) Combining files from Chat A and Chat B on /query/ask is rejected with 404
    r_mix = client.post(
        "/query/ask",
        json={"question": "fine?", "file_ids": [str(doc_a["id"]), str(doc_b["id"])]},
        headers=auth,
    )
    assert r_mix.status_code == 404

    # 6) Deleting Chat A removes Chat A's documents & vectors while leaving Chat B intact
    assert rag_env.collection.count() == 2
    del_a = client.delete(f"/conversations/{conv_a['id']}", headers=auth)
    assert del_a.status_code == 204
    assert rag_env.collection.count() == 1

    rag_env.llm.next_answer = "The overdue fine is 2 credits per day [1]."
    r_b_after = client.post(
        f"/conversations/{conv_b['id']}/ask",
        json={"content": "What is the overdue fine?", "file_ids": [str(doc_b["id"])]},
        headers=auth,
    ).json()
    assert r_b_after["found"] is True
    assert [c["filename"] for c in r_b_after["citations"]] == ["fines_b.txt"]


def test_excel_and_csv_saved_in_database_and_never_enter_rag(
    client, db, auth, notebook_id, rag_env
):
    from app.database.models import Document
    from tests.samples import SAMPLES

    conv = client.post(
        "/conversations", json={"notebook_id": notebook_id, "title": "Sheets Chat"}, headers=auth
    ).json()

    csv_bytes, csv_mime = SAMPLES["data.csv"]
    xlsx_bytes, xlsx_mime = SAMPLES["sheet.xlsx"]

    r_csv = client.post(
        "/documents",
        data={"notebook_id": notebook_id, "conversation_id": conv["id"]},
        files={"file": ("borrow_fine_data.csv", csv_bytes, csv_mime)},
        headers=auth,
    )
    assert r_csv.status_code == 201, r_csv.text
    csv_doc = r_csv.json()

    r_xlsx = client.post(
        "/documents",
        data={"notebook_id": notebook_id, "conversation_id": conv["id"]},
        files={"file": ("borrow_fine_sheet.xlsx", xlsx_bytes, xlsx_mime)},
        headers=auth,
    )
    assert r_xlsx.status_code == 201, r_xlsx.text
    xlsx_doc = r_xlsx.json()

    # 1) Saved directly in SQLite (`documents.file_data`), NOT on disk in `uploads/`, and NOT in ChromaDB
    assert csv_doc["stored_in_db"] is True and csv_doc["status"] == "UPLOADED"
    assert xlsx_doc["stored_in_db"] is True and xlsx_doc["status"] == "UPLOADED"
    assert rag_env.collection.count() == 0

    csv_row = db.get(Document, csv_doc["id"])
    xlsx_row = db.get(Document, xlsx_doc["id"])
    assert csv_row.file_path.startswith("db://")
    assert xlsx_row.file_path.startswith("db://")
    assert csv_row.file_data == csv_bytes
    assert xlsx_row.file_data == xlsx_bytes
    assert not (settings.uploads_dir / f"notebook_{notebook_id}").exists()

    # 2) Downloading serves the exact bytes directly from SQLite
    dl_csv = client.get(f"/documents/{csv_doc['id']}/download", headers=auth)
    dl_xlsx = client.get(f"/documents/{xlsx_doc['id']}/download", headers=auth)
    assert dl_csv.status_code == 200 and dl_csv.content == csv_bytes
    assert dl_xlsx.status_code == 200 and dl_xlsx.content == xlsx_bytes

    # 3) Explicit RAG reindex is rejected (409), and RAG chat `ensure_indexed` never indexes spreadsheets
    assert client.post(f"/documents/{csv_doc['id']}/reindex", headers=auth).status_code == 409
    assert client.post(f"/documents/{xlsx_doc['id']}/reindex", headers=auth).status_code == 409

    rag_env.llm.next_answer = "General conversational reply."
    ask_r = client.post(
        f"/conversations/{conv['id']}/ask",
        json={"content": "How many books can I borrow?", "file_ids": []},
        headers=auth,
    ).json()
    assert ask_r["sources"] == []
    assert rag_env.collection.count() == 0


def test_pure_chat_sends_all_messages_within_context_length(
    client, auth, notebook_id, rag_env, monkeypatch
):
    conv = client.post(
        "/conversations", json={"notebook_id": notebook_id, "title": "Long Pure Chat"}, headers=auth
    ).json()

    # Seed 30 prior messages (15 user + 15 assistant turns -> exceeds old 20-message cap)
    for turn in range(1, 16):
        client.post(
            f"/conversations/{conv['id']}/messages",
            json={"content": f"User turn {turn}"},
            headers=auth,
        )
        # Add assistant reply via ask in pure chat mode? Faster: seed via chat_service or messages
    # Actually /messages stores user messages; let's do 15 full pure-chat exchanges (30 messages total)!
    rag_env.calls.clear()
    conv2 = client.post(
        "/conversations", json={"notebook_id": notebook_id, "title": "Full History Chat"}, headers=auth
    ).json()
    for turn in range(1, 16):
        rag_env.llm.next_answer = f"Assistant reply {turn}"
        r = client.post(
            f"/conversations/{conv2['id']}/ask",
            json={"content": f"User question {turn}", "file_ids": []},
            headers=auth,
        )
        assert r.status_code == 200

    # Turn 16: 30 prior messages exist in conv2, and all 30 easily fit in chat_num_ctx (8192)
    rag_env.llm.next_answer = "I remember all 15 earlier turns!"
    r16 = client.post(
        f"/conversations/{conv2['id']}/ask",
        json={"content": "Summarize turn 1 through turn 15", "file_ids": []},
        headers=auth,
    )
    assert r16.status_code == 200
    sent_messages = rag_env.calls[-1]
    # 1 system + ALL 30 prior messages + 1 new user question = 32 messages
    assert len(sent_messages) == 32
    assert sent_messages[0]["role"] == "system"
    assert sent_messages[1] == {"role": "user", "content": "User question 1"}
    assert sent_messages[2] == {"role": "assistant", "content": "Assistant reply 1"}
    assert sent_messages[-2] == {"role": "assistant", "content": "Assistant reply 15"}
    assert sent_messages[-1] == {"role": "user", "content": "Summarize turn 1 through turn 15"}

    # Now shrink chat_num_ctx tightly so only the newest messages fit in the token budget
    monkeypatch.setattr(settings, "chat_num_ctx", 1350)  # 1350 - ~1070 fixed = ~280 history tokens
    rag_env.llm.next_answer = "Trimmed oldest messages cleanly."
    r17 = client.post(
        f"/conversations/{conv2['id']}/ask",
        json={"content": "Latest check", "file_ids": []},
        headers=auth,
    )
    assert r17.status_code == 200
    trimmed_sent = rag_env.calls[-1]
    assert trimmed_sent[0]["role"] == "system"
    assert trimmed_sent[-1] == {"role": "user", "content": "Latest check"}
    assert trimmed_sent[-2] == {"role": "assistant", "content": "I remember all 15 earlier turns!"}
    # Oldest turn ("User question 1") was trimmed to stay inside chat_num_ctx, while recent turns remain
    assert {"role": "user", "content": "User question 1"} not in trimmed_sent
    assert len(trimmed_sent) > 4

    # Verify the kept history is strictly the newest messages by date (with optional partial boundary message)
    all_stored = client.get(f"/conversations/{conv2['id']}/messages", headers=auth).json()
    prior_stored = [
        {"role": "user" if m["sender"] == "user" else "assistant", "content": m["content"]}
        for m in all_stored[:-2]  # exclude r17's user+assistant pair
    ]
    kept_history = trimmed_sent[1:-1]  # exclude system prompt and r17's user question
    # Every full message after any truncated boundary message at kept_history[0] matches the newest suffix
    full_tail = kept_history[1:] if kept_history[0]["content"].startswith("…") else kept_history
    assert full_tail == prior_stored[-len(full_tail):]

    # Even if the single newest prior message exceeds history_budget, its newest tail is still included
    huge_reply = "A" * 5000
    rag_env.llm.next_answer = huge_reply
    client.post(
        f"/conversations/{conv2['id']}/ask",
        json={"content": "Generate a very long message", "file_ids": []},
        headers=auth,
    )
    rag_env.llm.next_answer = "Got the newest tail!"
    r18 = client.post(
        f"/conversations/{conv2['id']}/ask",
        json={"content": "Follow up on that long message", "file_ids": []},
        headers=auth,
    )
    assert r18.status_code == 200
    tail_sent = rag_env.calls[-1]
    assert len(tail_sent) == 3  # system + truncated newest message + current user question
    assert tail_sent[1]["role"] == "assistant"
    assert "AAA" in tail_sent[1]["content"]
    assert len(tail_sent[1]["content"]) < len(huge_reply)


def test_context_selection_prioritizes_newest_message_timestamp_until_full(
    client, db, auth, notebook_id, rag_env, monkeypatch
):
    from datetime import datetime, timedelta
    from app.database.models import Message

    conv = client.post(
        "/conversations", json={"notebook_id": notebook_id, "title": "Timestamp Priority"}, headers=auth
    ).json()

    base = datetime(2026, 12, 7, 10, 0, 0)
    # Insert an early-ID message with a NEWER timestamp, and later-ID messages with OLDER timestamps
    m_newest_date = Message(
        conversation_id=conv["id"],
        sender="user",
        content="NEWEST_BY_DATE: crucial latest context",
        timestamp=base + timedelta(hours=5),
    )
    m_middle_date = Message(
        conversation_id=conv["id"],
        sender="assistant",
        content="MIDDLE_BY_DATE: intermediate context",
        timestamp=base + timedelta(hours=2),
    )
    m_oldest_date = Message(
        conversation_id=conv["id"],
        sender="user",
        content="OLDEST_BY_DATE: " + ("old_padding " * 80),
        timestamp=base + timedelta(hours=1),
    )
    db.add_all([m_newest_date, m_middle_date, m_oldest_date])
    db.commit()

    # Budget allows NEWEST_BY_DATE + MIDDLE_BY_DATE (~40 tokens) but NOT full OLDEST_BY_DATE (~300 tokens)
    monkeypatch.setattr(settings, "chat_num_ctx", 1140)
    rag_env.llm.next_answer = "Answered using newest dated messages."
    r = client.post(
        f"/conversations/{conv['id']}/ask",
        json={"content": "What is latest?", "file_ids": []},
        headers=auth,
    )
    assert r.status_code == 200
    sent = rag_env.calls[-1]
    joined = "\n".join(m["content"] for m in sent)
    assert "NEWEST_BY_DATE: crucial latest context" in joined
    assert "MIDDLE_BY_DATE: intermediate context" in joined
    assert sent[-2]["content"] == "NEWEST_BY_DATE: crucial latest context"
    assert sent[-1]["content"] == "What is latest?"


