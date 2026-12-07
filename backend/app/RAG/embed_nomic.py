import hashlib
import json
import os
import urllib.error
import urllib.request
from pathlib import Path
import numpy as np


# ==========================================
# 1. CONFIGURATION
# ==========================================

# Project root: matches Extract_Chunking.py
PROJECT_ROOT = Path(__file__).resolve().parents[3]

PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
EMBEDDINGS_DIR = PROJECT_ROOT / "data" / "embeddings"

# nomic-embed-text in Ollama is nomic-embed-text-v1.5 (same model as before),
# so the "search_document: " / "search_query: " prefixes are still required.
MODEL_NAME = os.getenv("EMBED_MODEL", "nomic-embed-text")
MODEL_KEY = "nomic"

# Ollama server (same env var as retrieval.py)
OLLAMA_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
OLLAMA_TIMEOUT = 300
OLLAMA_KEEP_ALIVE = "30m"      # keep the embedding model loaded in VRAM between requests

# If True, raise an error unless Ollama reports the model is loaded in GPU memory
REQUIRE_GPU = True

DOC_PREFIX = "search_document: "
QUERY_PREFIX = "search_query: "

DEFAULT_MAX_SEQ_LENGTH = 2048   # tokens (Ollama num_ctx); text beyond this is cut by the server
DEFAULT_BATCH_SIZE = 8


# ==========================================
# 2. LOAD & FILTER CHUNKS
# ==========================================

def load_chunks(document_id: str) -> list[dict]:
    """
    Load processed chunks from chunks.jsonl for a given document_id.
    """
    chunks_path = PROCESSED_DIR / document_id / "chunks.jsonl"

    if not chunks_path.exists():
        raise FileNotFoundError(
            f"Chunks file not found at: {chunks_path}\n"
            f"Run Extract_Chunking.py first to generate chunks.jsonl."
        )

    chunks = []
    with open(chunks_path, "r", encoding="utf-8") as file:
        for line in file:
            cleaned = line.strip()
            if cleaned:
                chunks.append(json.loads(cleaned))

    if not chunks:
        raise ValueError(f"No chunks found in: {chunks_path}")

    print(f"Loaded {len(chunks)} chunks for document '{document_id}'.")
    return chunks


def filter_embeddable(chunks: list[dict]) -> list[dict]:
    """
    Keep only chunks that can be embedded.

    Processing:
    1. Drop chunks with no text (an empty text still produces a vector,
       and that meaningless vector could show up in search results).
    2. Make sure chunk_id values are unique (the vector DB would
       silently overwrite duplicates).
    """
    usable = [
        chunk for chunk in chunks
        if (chunk.get("text") or chunk.get("raw_text") or "").strip()
    ]

    skipped = len(chunks) - len(usable)
    if skipped:
        print(f"Skipped {skipped} empty chunks.")

    if not usable:
        raise ValueError("No chunks with text to embed (scanned PDF without OCR?).")

    ids = [chunk.get("chunk_id") for chunk in usable]
    if any(chunk_id is None for chunk_id in ids):
        raise ValueError("One or more chunks are missing 'chunk_id'.")
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate chunk_id values found in chunks.jsonl.")

    return usable


# ==========================================
# 3. OLLAMA EMBEDDER (runs on the GPU through the Ollama server)
# ==========================================

class OllamaEmbedder:
    """Tiny client for Ollama's /api/embed endpoint."""

    def __init__(self, base_url: str, model: str, max_seq_length: int):
        self.base_url = base_url
        self.model = model
        self.max_seq_length = max_seq_length

    # ---- low-level HTTP ----
    def _request(self, path: str, payload: dict | None = None) -> dict:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST" if payload is not None else "GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=OLLAMA_TIMEOUT) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise RuntimeError(
                    f"Ollama does not have the model '{self.model}'. "
                    f"Run:  ollama pull {self.model}"
                ) from e
            raise RuntimeError(f"Ollama returned HTTP {e.code} for {path}: {e.read()[:300]!r}") from e
        except urllib.error.URLError as e:
            raise RuntimeError(
                f"Could not reach Ollama at {self.base_url} (is `ollama serve` running?): {e}"
            ) from e

    # ---- embeddings ----
    def encode(
        self,
        texts: list[str],
        batch_size: int = DEFAULT_BATCH_SIZE,
        normalize: bool = True,
        show_progress: bool = False,
    ) -> np.ndarray:
        vectors = []
        for start in range(0, len(texts), batch_size):
            batch = texts[start:start + batch_size]
            data = self._request("/api/embed", {
                "model": self.model,
                "input": batch,
                "truncate": True,
                "keep_alive": OLLAMA_KEEP_ALIVE,
                "options": {"num_ctx": self.max_seq_length},
            })
            embs = data.get("embeddings")
            if not embs or len(embs) != len(batch):
                raise RuntimeError(
                    f"Ollama returned {len(embs or [])} embeddings for {len(batch)} texts."
                )
            vectors.extend(embs)
            if show_progress:
                print(f"  embedded {min(start + batch_size, len(texts))}/{len(texts)}")

        arr = np.asarray(vectors, dtype=np.float32)
        if normalize:
            norms = np.linalg.norm(arr, axis=1, keepdims=True)
            arr = arr / np.clip(norms, 1e-12, None)
        return arr

    # ---- GPU check ----
    def gpu_status(self) -> tuple[bool | None, str]:
        """
        Ask Ollama (/api/ps) where the model is loaded.
        Returns (on_gpu, description). on_gpu is None if the model is not listed.
        """
        data = self._request("/api/ps")
        wanted = self.model.split(":")[0]
        for m in data.get("models", []):
            name = (m.get("name") or m.get("model") or "")
            if name.split(":")[0] == wanted:
                size = int(m.get("size", 0))
                vram = int(m.get("size_vram", 0))
                mb = lambda x: f"{x / 1024 / 1024:.0f} MB"
                if vram <= 0:
                    return False, f"loaded on CPU only ({mb(size)} in RAM, 0 MB in VRAM)"
                if vram < size:
                    return True, f"PARTLY on GPU ({mb(vram)} of {mb(size)} in VRAM)"
                return True, f"fully on GPU ({mb(vram)} in VRAM)"
        return None, "model is not listed by Ollama /api/ps"

    def assert_gpu(self) -> None:
        on_gpu, info = self.gpu_status()
        print(f"Ollama model '{self.model}': {info}")
        if REQUIRE_GPU and on_gpu is False:
            raise RuntimeError(
                f"Ollama is running '{self.model}' on the CPU, but the GPU is required.\n"
                "  - Check `nvidia-smi` and that the Ollama server sees your GPU "
                "(look for 'inference compute' / 'library=cuda' in the Ollama server log).\n"
                "  - Update the NVIDIA driver and restart Ollama.\n"
                "  - Make sure no env var like CUDA_VISIBLE_DEVICES=-1 is set for the Ollama server."
            )


def load_nomic_model(
    max_seq_length: int = DEFAULT_MAX_SEQ_LENGTH,
) -> OllamaEmbedder:
    """
    Connect to the Ollama server, load nomic-embed-text with a warm-up request,
    and verify it is running on the GPU.
    """
    print(f"Connecting to Ollama at {OLLAMA_URL} (model '{MODEL_NAME}')...")
    embedder = OllamaEmbedder(OLLAMA_URL, MODEL_NAME, max_seq_length)

    # warm-up request: forces Ollama to load the model into memory
    embedder.encode([f"{DOC_PREFIX}warm-up"], batch_size=1)
    embedder.assert_gpu()

    print(f"Model ready (num_ctx={max_seq_length}).")
    return embedder


# Holds the single embedder (the first call loads the model into VRAM)
_model_cache = {"model": None}


def get_model(max_seq_length: int = DEFAULT_MAX_SEQ_LENGTH) -> OllamaEmbedder:
    """
    Create the Ollama embedder ONCE and reuse it for every document and query.

    Note: changing max_seq_length changes Ollama's num_ctx, which makes the
    server reload the model on the next request.
    """
    if _model_cache["model"] is None:
        _model_cache["model"] = load_nomic_model(max_seq_length=max_seq_length)
    else:
        _model_cache["model"].max_seq_length = max_seq_length

    return _model_cache["model"]


def build_embedding_texts(chunks: list[dict]) -> list[str]:
    """
    Use contextualized `text` (which includes headings/section context)
    and fall back to `raw_text` if needed, prefixed for Nomic documents.
    """
    texts = []
    for chunk in chunks:
        content = (chunk.get("text") or chunk.get("raw_text") or "").strip()
        texts.append(f"{DOC_PREFIX}{content}")
    return texts


def text_fingerprints(chunks: list[dict]) -> np.ndarray:
    """
    One short hash per chunk, computed from the exact prefixed text that gets embedded.
    Saved next to the vectors so we can tell later if the text or prefix changed.
    """
    return np.array(
        [
            hashlib.md5(text.encode("utf-8")).hexdigest()
            for text in build_embedding_texts(chunks)
        ]
    )


def check_truncation(model: OllamaEmbedder, texts: list[str]) -> int:
    """
    Warn about chunks that are probably longer than the model limit.
    There is no local tokenizer any more, so this is an estimate
    (about 3 characters per token is a safe lower bound).
    Text beyond num_ctx is NOT embedded, so the end of such a chunk
    can never be found by search.
    """
    lengths = [len(text) for text in texts]
    max_chars = model.max_seq_length * 3
    too_long = sum(length > max_chars for length in lengths)

    print(
        f"Characters per chunk: min={min(lengths)}, "
        f"avg={sum(lengths) / len(lengths):.0f}, max={max(lengths)}"
    )

    if too_long:
        print(
            f"WARNING: {too_long} chunks may exceed {model.max_seq_length} tokens "
            f"and could be truncated."
        )

    return too_long


def encode_chunks(
    model: OllamaEmbedder,
    chunks: list[dict],
    batch_size: int = DEFAULT_BATCH_SIZE,
    normalize: bool = True,
) -> np.ndarray:
    """
    Generate dense embeddings for all chunks and validate vector integrity.
    """
    texts = build_embedding_texts(chunks)

    check_truncation(model, texts)

    print(f"Encoding {len(texts)} chunks with batch_size={batch_size}...")
    embeddings = model.encode(
        texts,
        batch_size=batch_size,
        normalize=normalize,
        show_progress=True,
    )

    if embeddings.shape[0] != len(chunks):
        raise ValueError(
            f"Embedding count mismatch: got {embeddings.shape[0]}, expected {len(chunks)}."
        )

    if np.isnan(embeddings).any() or np.isinf(embeddings).any():
        raise ValueError("Generated embeddings contain NaN or Inf values.")

    norms = np.linalg.norm(embeddings, axis=1)

    # Normalized vectors must have length ~1 (a zero vector would break cosine search)
    if normalize and not np.allclose(norms, 1.0, atol=1e-3):
        raise ValueError(
            f"Embeddings are not unit-length: norm range [{norms.min():.4f}, {norms.max():.4f}]"
        )

    print(
        f"Embeddings generated: shape={embeddings.shape}, dtype={embeddings.dtype}, "
        f"norm_range=[{norms.min():.4f}, {norms.max():.4f}]"
    )

    return embeddings


# ==========================================
# 4. SAVE EMBEDDINGS & METADATA
# ==========================================

def save_embeddings(
    document_id: str,
    chunks: list[dict],
    embeddings: np.ndarray,
) -> Path:
    """
    Save dense vectors in compressed NPZ format and metadata in JSONL format.
    """
    output_dir = EMBEDDINGS_DIR / document_id / MODEL_KEY
    output_dir.mkdir(parents=True, exist_ok=True)

    npz_path = output_dir / "embeddings.npz"
    meta_path = output_dir / "chunks_meta.jsonl"

    chunk_ids = np.array(
        [chunk.get("chunk_id", f"{document_id}_{i}") for i, chunk in enumerate(chunks)]
    )

    np.savez_compressed(
        npz_path,
        embeddings=embeddings,
        chunk_ids=chunk_ids,
        text_hashes=text_fingerprints(chunks),
    )

    with open(meta_path, "w", encoding="utf-8") as meta_file:
        for idx, chunk in enumerate(chunks):
            record = {
                "vector_index": idx,
                "chunk_id": chunk.get("chunk_id", f"{document_id}_{idx}"),
                "document_id": chunk.get("document_id", document_id),
                "chunk_index": chunk.get("chunk_index", idx),
                "page_numbers": chunk.get("page_numbers", []),
                "headings": chunk.get("headings", []),
                "section": chunk.get("section"),
                "slide_number": chunk.get("slide_number"),
                "captions": chunk.get("captions", []),
                "model_key": MODEL_KEY,
                "model_name": f"ollama:{MODEL_NAME}",
                "text": chunk.get("text", ""),
                # Original text without the heading prefix: best for showing
                # the user the source passage in citations.
                "raw_text": chunk.get("raw_text", ""),
            }
            meta_file.write(json.dumps(record, ensure_ascii=False) + "\n")

    print(f"Saved embeddings to: {npz_path}")
    print(f"Saved metadata to:   {meta_path}")
    return output_dir


def embeddings_are_current(
    npz_path: Path,
    meta_path: Path,
    chunks: list[dict],
) -> bool:
    """
    True only if saved embeddings exist AND were built from exactly the
    current chunks: same chunk_ids, same order, AND same text.
    If the chunking or the document changed since the last run, the old
    vectors are stale and must be rebuilt.
    """
    if not (npz_path.exists() and meta_path.exists()):
        return False

    data = np.load(npz_path)

    # Files saved by an older version have no text hashes -> treat as stale
    if "text_hashes" not in data.files:
        return False

    same_ids = data["chunk_ids"].tolist() == [chunk.get("chunk_id") for chunk in chunks]
    same_text = data["text_hashes"].tolist() == text_fingerprints(chunks).tolist()

    return same_ids and same_text


# ==========================================
# 5. QUERY EMBEDDING HELPER (FOR RETRIEVAL)
# ==========================================

def embed_query(
    query: str,
    model: OllamaEmbedder | None = None,
    normalize: bool = True,
) -> np.ndarray:
    """
    Embed a single search query using Nomic's required query prefix.
    Uses the shared cached model when none is passed.
    """
    cleaned_query = query.strip()
    if not cleaned_query:
        raise ValueError("Query text cannot be empty.")

    model = model or get_model()

    query_vec = model.encode(
        [f"{QUERY_PREFIX}{cleaned_query}"],
        batch_size=1,
        normalize=normalize,
    )[0]

    return query_vec


# ==========================================
# 6. PIPELINE RUNNER
# ==========================================

def run_embedding_pipeline(
    document_id: str,
    batch_size: int = DEFAULT_BATCH_SIZE,
    max_seq_length: int = DEFAULT_MAX_SEQ_LENGTH,
    overwrite: bool = True,
    model: OllamaEmbedder | None = None,
) -> dict:
    """
    Run the complete Nomic embedding stage for one document.

    Processing:
    1. Load chunks and drop the ones that cannot be embedded.
    2. If overwrite=False and up-to-date embeddings exist, reuse them.
    3. Otherwise embed (model is loaded once and cached) and save.
    """
    output_dir = EMBEDDINGS_DIR / document_id / MODEL_KEY
    npz_path = output_dir / "embeddings.npz"
    meta_path = output_dir / "chunks_meta.jsonl"

    # Step 1: Load and filter chunks
    chunks = filter_embeddable(load_chunks(document_id))

    # Step 2: Reuse existing embeddings only if they match the current chunks
    if not overwrite:
        if embeddings_are_current(npz_path, meta_path, chunks):
            print(f"Skipping '{document_id}': embeddings already up to date at {output_dir}")
            data = np.load(npz_path)
            return {
                "document_id": document_id,
                "embeddings": data["embeddings"],
                "output_dir": output_dir,
                "skipped": True,
            }

        if npz_path.exists():
            print("Existing embeddings are stale (chunks changed). Re-embedding...")

    # Step 3: Embed and save
    if model is None:
        model = get_model(max_seq_length)

    embeddings = encode_chunks(
        model=model,
        chunks=chunks,
        batch_size=batch_size,
        normalize=True,
    )

    save_embeddings(
        document_id=document_id,
        chunks=chunks,
        embeddings=embeddings,
    )

    return {
        "document_id": document_id,
        "embeddings": embeddings,
        "output_dir": output_dir,
        "skipped": False,
    }


# ==========================================
# 7. EXECUTION
# ==========================================

if __name__ == "__main__":
    # Matches the PDF stem used in Extract_Chunking.py
    document_id = "Local Smart Notebook project proposal (1)"

    run_embedding_pipeline(
        document_id=document_id,
        batch_size=DEFAULT_BATCH_SIZE,
        max_seq_length=DEFAULT_MAX_SEQ_LENGTH,
        overwrite=True,
    )