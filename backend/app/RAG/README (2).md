# Local Smart Notebook - RAG Pipeline (Steps 1 to 5)

Pipeline: **File -> Extract text -> Chunking -> Embedding -> Vector DB -> Retrieval**

| Step | Tool | File |
|---|---|---|
| 1. Extract text | Docling | `Extract_Chunking.py` |
| 2. Chunking | Docling HybridChunker | `Extract_Chunking.py` |
| 3. Embedding | nomic-embed-text-v1.5 (768-dim) | `embed_nomic.py` |
| 4. Vector DB | ChromaDB (cosine) | `vector_store.py` |
| 5. Retrieval | embed query + search + filter | `retrieval.py` |

Extra files: `embed_bge_m3.py` (alternative model), `vector_db_check.py` (inspect the DB), `quick_test_retrieval.py` (manual retrieval test).

---

## 1. Requirements

- Windows + VS Code with the **Python** extension
- **Python 3.12** (3.11 also works). **Do not use 3.14**: the pinned `tokenizers` has no prebuilt package for it and tries to compile with Rust.
- Internet for the **first run only** (models download once, about 550 MB for nomic plus the Docling models)

## 2. Folder structure

The scripts find the project root with `parents[3]`, so they must sit exactly three folders below it:

```
Rag system test/                  <- project root (open this folder in VS Code)
|-- data/
|   |-- uploads/                  <- put the PDF here
|   |-- processed/                <- created automatically (chunks.jsonl, ...)
|   |-- embeddings/               <- created automatically
|   `-- chromadb/                 <- created automatically
|-- venv312/                      <- virtual environment
`-- Backend/app/rag/              <- all .py files go here
    |-- Extract_Chunking.py
    |-- embed_nomic.py
    |-- embed_bge_m3.py
    |-- vector_store.py
    |-- vector_db_check.py
    |-- quick_test_retrieval.py
    `-- retrieval.py
```

Test PDF: `data/uploads/Local Smart Notebook project proposal (1).pdf`
(the file name is used inside the scripts; if you use another PDF, change the name in `Extract_Chunking.py`, `vector_store.py` and the test questions in `retrieval.py`).

## 3. One-time setup

Open the terminal in VS Code (Ctrl+`) in the project root.

**3.1 Allow scripts in PowerShell** (fixes "running scripts is disabled"):
```
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```

**3.2 Create and activate the virtual environment with Python 3.12:**
```
py -3.12 -m venv venv312
venv312\Scripts\activate
python --version        # must print 3.12.x
```

**3.3 Install the packages** (the two pinned versions fix the nomic error `'NomicBertModel' object has no attribute 'get_extended_attention_mask'`):
```
python -m pip install --upgrade pip
pip install docling chromadb numpy pandas einops "transformers==4.44.2" "sentence-transformers==3.1.1"
```

**3.4 Check the versions:**
```
python -c "import numpy, transformers, sentence_transformers; print(numpy.__version__, transformers.__version__, sentence_transformers.__version__)"
```
Expected: `transformers` = `4.44.2`, `sentence-transformers` = `3.1.1`, no errors.

**3.5 Select the interpreter in VS Code:** Ctrl+Shift+P -> *Python: Select Interpreter* -> choose the one inside `venv312`.

## 4. Run the pipeline (in this order)

```
cd Backend\app\rag
```

### Step 1 + 2: Extract and chunk
```
python Extract_Chunking.py
```
Expected:
- `Conversion status: SUCCESS`, 5 pages
- TOC/References chunks removed (1 or more)
- about 8 to 15 final chunks
- creates `data/processed/Local Smart Notebook project proposal (1)/chunks.jsonl`

### Step 3 + 4: Embed and store in ChromaDB
```
python vector_store.py
```
Expected:
- `Embeddings generated: shape=(N, 768)`
- `Stored N chunks in ChromaDB for file '...pdf'`
- ids used: user `u1`, conversation `c1`, file `f1`

The first run downloads the nomic model (needs internet).

### Check the database (optional)
```
python vector_db_check.py
```
Expected: total chunks = N, vector dim = 768, `user_id` and `conversation_id` filled in.

### Step 5: Retrieval
```
Fix 3: Make it permanent for your user
setx HF_HUB_OFFLINE 1

Close and reopen VS Code afterwards, since existing terminals don't see the change.
`HF_HUB_OFFLINE=1` stops the model from contacting huggingface.co on every run (this removes the long "Retrying in 8s" messages). It requires the model to be downloaded already, so run `vector_store.py` once with internet first.

To make it automatic, add these lines at the very top of `embed_nomic.py`:
```python
import os
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
```

## 5. Expected output of `retrieval.py`

| Question | Expected |
|---|---|
| What is the main goal of Local Smart Notebook? | `has_evidence=True`, top chunk from "1.1 Project Goal" |
| What models or tools are used in this project? | `has_evidence=True`, top chunk is the technology table |
| What is the recipe for chocolate cake? | `has_evidence=False`, no chunks |

More questions to try: language model used (Qwen 2.5 7B), summarization approach, biggest risk (hallucination), project length (16 weeks), team size (5). A question about the **budget** must find nothing, because the document never mentions one.

## 6. How retrieval works (`retrieval.py`)

1. `embed_query()` embeds the question with the same nomic model used for indexing (prefix `search_query: `).
2. ChromaDB returns the top 20 candidates, filtered by `user_id`, `conversation_id` and optionally `file_id`.
3. Score = `1 - cosine distance`. Chunks below `MIN_SCORE` and duplicate texts are dropped; the best `top_k` (5) are kept.
4. Optional `with_neighbors=True` adds the chunk before and after each hit.
5. The result has `has_evidence`. If it is `False`, `build_prompt()` returns `None` and the answer is "I couldn't find this in your documents" without calling the LLM (anti-hallucination).
6. `format_context()` builds numbered sources `[1]`, `[2]` with file, page and section for the LLM and the UI. `to_sources()` returns them for the frontend.

Each chunk keeps: chunk id, file id/name, page number, section, text.

### Tuning `MIN_SCORE` (default 0.30)
Run relevant questions and off-topic questions, compare their `best_score`, and set `MIN_SCORE` in the gap (for example relevant 0.55 to 0.75, chocolate cake 0.35 -> use 0.45). If an off-topic question returns results, raise it; if a valid question returns nothing, lower it.

## 7. Troubleshooting

| Problem | Cause | Fix |
|---|---|---|
| `running scripts is disabled on this system` | PowerShell policy | Step 3.1, or use Command Prompt and `activate.bat` |
| `Failed building wheel for tokenizers` / `link.exe not found` | Python 3.14 | Use Python 3.12 (step 3.2) |
| `numpy._core._multiarray_umath` / `cp314` files | Old venv mixed with a new Python | Create a fresh venv with a new name |
| Cannot delete `.venv` (directory not empty) | Files locked by VS Code/Python | Use a new venv name (`venv312`) |
| `get_extended_attention_mask` AttributeError | `transformers` too new | Pin `transformers==4.44.2` and `sentence-transformers==3.1.1` |
| Long `Retrying in 8s` messages, `getaddrinfo failed` | Model tries to reach huggingface.co | `$env:HF_HUB_OFFLINE = "1"` |
| `ModuleNotFoundError` | venv not active or wrong interpreter | Activate the venv and select it in VS Code |
| `FileNotFoundError ... chunks.jsonl` | Step 1 not run, or wrong folder depth | Run `Extract_Chunking.py`; check `parents[3]` layout |
| `has_evidence=False` for valid questions | `MIN_SCORE` too high, or ids differ from `u1/c1` | Lower `MIN_SCORE`; check ids with `vector_db_check.py` |
| Off-topic question returns chunks | `MIN_SCORE` too low | Raise `MIN_SCORE` |
| Dimension mismatch / empty results after changing models | Old Chroma folder from another model | Delete `data/chromadb` and run `vector_store.py` again |

## 8. Next steps

- Connect an LLM (for example Qwen 2.5 7B through Ollama) with `build_prompt(result)`.
- Add the **Check** step: verify every claim in the answer appears in the retrieved chunks.
- Load the embedding model once at server start, not on each request.
- Optional quality upgrades: a reranker (bge-reranker-v2-m3) and keyword search next to vector search.
