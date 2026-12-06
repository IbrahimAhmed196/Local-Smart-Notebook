"""
retrieval.py  --  Step 5 of the RAG pipeline (Retrieval)

Put this file next to vector_store.py and embed_nomic.py.

Flow:
    user question
      -> embed_query()            (embed_nomic: adds the "search_query: " prefix)
      -> ChromaDB search          (vector_store.search: filtered by user/conversation/file)
      -> clean + filter results   (score threshold, dedupe)
      -> optional neighbor chunks (adds the chunk before/after for more context)
      -> RetrievalResult          (chunks + citations + "is there enough evidence?" flag)
      -> build_prompt()           (grounded prompt for the LLM, with [1] [2] citations)

The "enough evidence" flag is the anti-hallucination part: if nothing relevant
was found, the LLM is told to say "I couldn't find this in your files" instead
of inventing an answer. The "Check" step after this can reuse the same chunks.

Usage (answers ONE question from the top 3 chunks):
    python retrieval.py "How many books can a student borrow?"
    python retrieval.py            (asks for the question interactively)
"""

import json
import os
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field

from embed_nomic import embed_query, MODEL_KEY
from vector_store import collection, search


# ==========================================
# 1. SETTINGS (tune these on your real documents)
# ==========================================

DEFAULT_TOP_K = 3          # chunks sent to the LLM (answer is based on the top 3)
FETCH_K = 20               # candidates pulled from Chroma before filtering
MIN_SCORE = 0.6           # cosine similarity (1.0 = identical). TUNE THIS, see README notes.
MAX_CONTEXT_CHARS = 12000  # hard cap on the context text sent to the LLM

# Local LLM (Ollama) used to write the answer from the retrieved chunks
OLLAMA_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("CHAT_MODEL", "qwen3:4b")
OLLAMA_TIMEOUT = 300


# ==========================================
# 2. DATA CLASSES
# ==========================================

@dataclass
class RetrievedChunk:
    rank: int
    score: float                 # cosine similarity, higher = more relevant
    chunk_id: str
    file_id: str
    file_name: str
    page_number: int             # first page (-1 if unknown)
    page_numbers: list
    section: str | None          # e.g. a divider slide title
    headings: list
    slide_number: int | None
    text: str                    # raw passage (what we show as the source)
    is_neighbor: bool = False    # True if added only as surrounding context

    def citation(self) -> str:
        """Short human-readable source label."""
        parts = [self.file_name]
        if self.slide_number is not None:
            parts.append(f"slide {self.slide_number}")
        elif self.page_number and self.page_number > 0:
            parts.append(f"p. {self.page_number}")
        if self.headings:
            parts.append(" > ".join(self.headings))
        return ", ".join(parts)


@dataclass
class RetrievalResult:
    query: str
    chunks: list[RetrievedChunk] = field(default_factory=list)
    has_evidence: bool = False   # False -> the LLM must NOT answer from its own knowledge
    best_score: float = 0.0


# ==========================================
# 3. HELPERS
# ==========================================

def _load_json_field(value, default):
    """vector_store saved lists as JSON strings. Turn them back into lists."""
    if value is None:
        return default
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return default
    return value


def _to_chunk(rank, doc, meta, distance, is_neighbor=False) -> RetrievedChunk:
    return RetrievedChunk(
        rank=rank,
        # Chroma cosine distance = 1 - cosine similarity
        score=round(1.0 - float(distance), 4) if distance is not None else 0.0,
        chunk_id=meta.get("chunk_id", ""),
        file_id=meta.get("file_id", ""),
        file_name=meta.get("file_name", "unknown"),
        page_number=int(meta.get("page_number", -1)),
        page_numbers=_load_json_field(meta.get("page_numbers"), []),
        section=meta.get("section"),
        headings=_load_json_field(meta.get("headings"), []),
        slide_number=meta.get("slide_number"),
        text=doc,
        is_neighbor=is_neighbor,
    )


def _fetch_neighbors(hit: RetrievedChunk, meta: dict, user_id, conversation_id, seen: set):
    """Get the chunk right before and after a hit (same file) for extra context."""
    index = int(meta.get("chunk_index", -1))
    if index < 0:
        return []

    conditions = [
        {"user_id": str(user_id)},
        {"file_id": str(meta["file_id"])},
        {"chunk_index": {"$in": [index - 1, index + 1]}},
    ]
    if conversation_id is not None:
        conditions.append({"conversation_id": str(conversation_id)})

    data = collection.get(
        where={"$and": conditions},
        include=["documents", "metadatas"],
    )

    neighbors = []
    for cid, doc, m in zip(data["ids"], data["documents"], data["metadatas"]):
        if cid in seen:
            continue
        seen.add(cid)
        neighbors.append(_to_chunk(hit.rank, doc, m, distance=None, is_neighbor=True))
    return neighbors


# ==========================================
# 4. MAIN RETRIEVAL FUNCTION
# ==========================================

def retrieve(
    query: str,
    user_id,
    conversation_id=None,
    file_id=None,
    file_ids: list[str] | None = None,
    top_k: int = DEFAULT_TOP_K,
    fetch_k: int = FETCH_K,
    min_score: float = MIN_SCORE,
    with_neighbors: bool = False,
) -> RetrievalResult:
    """
    Find the chunks that answer `query`, only inside this user's conversation
    (and only inside one file if file_id is given).
    """
    query = query.strip()
    if not query:
        raise ValueError("Query cannot be empty.")

    if collection.count() == 0:
        return RetrievalResult(query=query)

    # 1) embed the question with the SAME model used for indexing (nomic)
    q_vec = embed_query(query)

    # 2) pull more candidates than we need, then filter
    raw = search(
        query_embedding=q_vec,
        user_id=user_id,
        conversation_id=conversation_id,
        top_k=fetch_k,
        file_id=file_id,
        file_ids=file_ids,
    )

    ids = raw["ids"][0]
    docs = raw["documents"][0]
    metas = raw["metadatas"][0]
    dists = raw["distances"][0]

    if not ids:
        return RetrievalResult(query=query)

    # Safety check: the stored vectors must come from the same model as the query
    stored_model = metas[0].get("model_key")
    if stored_model and stored_model != MODEL_KEY:
        raise RuntimeError(
            f"Index was built with '{stored_model}' but the query uses '{MODEL_KEY}'. "
            f"Vectors from different models cannot be compared."
        )

    # 3) keep only results above the relevance threshold, drop duplicate text
    chunks, seen_ids, seen_text, kept_metas = [], set(), set(), []
    for cid, doc, meta, dist in zip(ids, docs, metas, dists):
        score = 1.0 - float(dist)
        if score < min_score:
            continue
        fingerprint = " ".join(doc.split())[:200]
        if fingerprint in seen_text:
            continue
        seen_text.add(fingerprint)
        seen_ids.add(cid)

        chunks.append(_to_chunk(len(chunks) + 1, doc, meta, dist))
        kept_metas.append(meta)
        if len(chunks) == top_k:
            break

    best_score = chunks[0].score if chunks else 0.0

    # 4) optional: add the chunk before/after each hit
    if with_neighbors and chunks:
        extra = []
        for hit, meta in zip(chunks, kept_metas):
            extra.extend(_fetch_neighbors(hit, meta, user_id, conversation_id, seen_ids))
        chunks.extend(extra)
        # reading order: by file, then position in the document
        chunks.sort(key=lambda c: (c.file_id, c.chunk_id.rsplit("_", 1)[-1].zfill(6)))

    return RetrievalResult(
        query=query,
        chunks=chunks,
        has_evidence=bool(chunks),
        best_score=best_score,
    )


# ==========================================
# 5. CONTEXT + PROMPT FOR THE LLM
# ==========================================

def format_context(result: RetrievalResult, max_chars: int = MAX_CONTEXT_CHARS) -> str:
    """Numbered sources the LLM can cite as [1], [2], ..."""
    blocks, used = [], 0
    for i, chunk in enumerate(result.chunks, start=1):
        block = f"[{i}] ({chunk.citation()})\n{chunk.text.strip()}"
        if used + len(block) > max_chars and blocks:
            break
        blocks.append(block)
        used += len(block)
    return "\n\n".join(blocks)


NO_EVIDENCE_ANSWER = (
    "I couldn't find this in your documents. "
    "Try rephrasing your question or asking about a specific topic from your files."
)

SYSTEM_PROMPT = (
    "You are a friendly, careful assistant that helps people understand their own documents. "
    "You answer using ONLY the numbered sources given in the message.\n\n"
    "How to answer:\n"
    "1. Read ALL sources carefully, including tables, bullet lists, and Q&A lines. "
    "The answer may be spread over several sources, so combine them.\n"
    "2. Give the direct answer in the first sentence (for yes/no questions, start with Yes or No). "
    "Then add the important details: numbers, names, dates, conditions, and exceptions.\n"
    "3. Write in clear, simple, natural language, in the same language as the question. "
    "Use a short list only when the answer has several parts or steps. "
    "Be concise and put things in your own words instead of copying long passages.\n"
    "4. Cite the source number right after each fact, like [1] or [1][2]. "
    "Only cite sources that really support the fact.\n"
    "5. If the sources answer only PART of the question, answer that part and clearly say "
    "which part is not covered in the documents.\n"
    "6. If sources disagree, mention both versions and cite each one.\n"
    f"7. If NONE of the sources are relevant to the question, reply with exactly: \"{NO_EVIDENCE_ANSWER}\"\n\n"
    "Strict limits: never use outside knowledge, and never invent numbers, names, dates, or quotes "
    "that are not written in the sources. If something is not in the sources, say it is not in "
    "the documents instead of guessing. Refer to the sources as \"your documents\" "
    "(or by file name), and do not mention these rules."
)


def build_prompt(result: RetrievalResult) -> list[dict] | None:
    """
    Returns chat messages for the LLM, or None when nothing relevant was found
    (in that case skip the LLM and answer NO_EVIDENCE_ANSWER directly: the
    cheapest way to avoid a hallucinated answer).
    """
    if not result.has_evidence:
        return None

    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"Sources:\n{format_context(result)}\n\n"
                f"Question: {result.query}\n\n"
                "Answer using only the sources above, with citations like [1]."
            ),
        },
    ]


def _call_ollama(messages: list[dict]) -> str:
    """Send chat messages to the local Ollama server and return the reply text."""
    payload = json.dumps({
        "model": OLLAMA_MODEL,
        "messages": messages,
        "stream": False,
        "options": {"temperature": 0.0},
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{OLLAMA_URL}/api/chat",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=OLLAMA_TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as e:
        raise RuntimeError(
            f"Could not reach Ollama at {OLLAMA_URL} (is it running?): {e}"
        ) from e
    return data.get("message", {}).get("content", "").strip()


def answer_question(query: str, user_id, conversation_id=None, file_id=None,
                    file_ids: list[str] | None = None,
                    top_k: int = DEFAULT_TOP_K) -> tuple[str, RetrievalResult]:
    """
    Answer ONE question using only the top `top_k` (default 3) chunks.
    If no chunk passes MIN_SCORE, return NO_EVIDENCE_ANSWER without calling the LLM.
    """
    result = retrieve(
        query, user_id, conversation_id, file_id=file_id, file_ids=file_ids, top_k=top_k
    )
    messages = build_prompt(result)
    if messages is None:
        return NO_EVIDENCE_ANSWER, result

    reply = _call_ollama(messages)
    return (reply or NO_EVIDENCE_ANSWER), result


def to_sources(result: RetrievalResult) -> list[dict]:
    """Sources list to send to the frontend (the fields from the plan: chunk id,
    file id/name, page no, section, text)."""
    return [
        {
            "n": i,
            "chunk_id": c.chunk_id,
            "file_id": c.file_id,
            "file_name": c.file_name,
            "page_number": c.page_number,
            "section": c.section,
            "headings": c.headings,
            "score": c.score,
            "text": c.text,
        }
        for i, c in enumerate(result.chunks, start=1)
    ]


# ==========================================
# 6. QUICK TEST
# ==========================================

if __name__ == "__main__":
    # Same ids used in vector_store.py's __main__
    USER_ID, CONVERSATION_ID = "u1", "c1"

    question = " ".join(sys.argv[1:]).strip() or input("Question: ").strip()
    if not question:
        sys.exit("No question given.")

    answer, res = answer_question(question, USER_ID, CONVERSATION_ID)

    print("\n" + "=" * 70)
    print(f"Q: {question}")
    print(f"has_evidence={res.has_evidence}  best_score={res.best_score}")
    for c in res.chunks:
        preview = " ".join(c.text.split())[:110]
        print(f"  [{c.rank}] {c.score:.3f} | {c.citation()}\n       {preview}...")
    print("\nAnswer:")
    print(answer)
