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

Quick test:
    python retrieval.py
"""

import json
from dataclasses import dataclass, field

from embed_nomic import embed_query, MODEL_KEY
from vector_store import collection, search


# ==========================================
# 1. SETTINGS (tune these on your real documents)
# ==========================================

DEFAULT_TOP_K = 5          # chunks sent to the LLM
FETCH_K = 20               # candidates pulled from Chroma before filtering
MIN_SCORE = 0.30           # cosine similarity (1.0 = identical). TUNE THIS, see README notes.
MAX_CONTEXT_CHARS = 12000  # hard cap on the context text sent to the LLM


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

    data = collection.get(
        where={"$and": [
            {"user_id": str(user_id)},
            {"conversation_id": str(conversation_id)},
            {"file_id": str(meta["file_id"])},
            {"chunk_index": {"$in": [index - 1, index + 1]}},
        ]},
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
    conversation_id,
    file_id=None,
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


SYSTEM_PROMPT = (
    "You answer questions using ONLY the numbered sources provided below.\n"
    "Rules:\n"
    "1. If the sources do not contain the answer, reply exactly: "
    "\"I couldn't find this in your documents.\" Do not use outside knowledge.\n"
    "2. Cite the source number after each claim, like [1] or [2][3].\n"
    "3. Never invent numbers, names, or quotes that are not in the sources.\n"
    "4. If the sources only partly answer, say what is missing."
)

NO_EVIDENCE_ANSWER = "I couldn't find this in your documents."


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
            "content": f"Sources:\n{format_context(result)}\n\nQuestion: {result.query}",
        },
    ]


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

    questions = [
        "What is the main goal of Local Smart Notebook?",
        "What models or tools are used in this project?",
        "What is the recipe for chocolate cake?",   # off-topic: should find NO evidence
    ]

    for q in questions:
        res = retrieve(q, USER_ID, CONVERSATION_ID, with_neighbors=False)
        print("\n" + "=" * 70)
        print(f"Q: {q}")
        print(f"has_evidence={res.has_evidence}  best_score={res.best_score}")
        for c in res.chunks:
            preview = " ".join(c.text.split())[:110]
            print(f"  #{c.rank} {c.score:.3f} | {c.citation()}\n       {preview}...")
