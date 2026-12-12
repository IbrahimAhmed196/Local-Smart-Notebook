# AI-driven layout-selection engine

## What was added
- `layout_selection.py` extracts structural signals from the report and analyzed items.
- It asks the local Ollama model (`INFOGRAPHIC_LAYOUT_MODEL`, default `qwen2.5:3b`) to choose among the four implemented templates: `process`, `timeline`, `comparison`, `statistics`.
- The AI only selects a layout. It cannot alter infographic text, numbers, source references, or evidence.
- A deterministic scorer checks dated items, sequence/workflow cues, comparison cues, and numeric metrics.
- Hard feasibility checks reject unsuitable choices (for example, a timeline with no dated evidence).
- If Ollama is offline, times out, returns invalid JSON, or chooses an infeasible layout, the engine falls back to deterministic scoring. Generation can continue offline without a second AI call succeeding.
- The selector is integrated into `analysis.py` after items and source evidence are assembled, before the existing Pydantic validation and evidence verification stages.
- Selection details are logged, including selected layout, confidence, reason, and whether Ollama or the heuristic selected it.

## Configuration
Environment variables (all optional):
- `OLLAMA_URL` — default `http://localhost:11434/api/chat`
- `INFOGRAPHIC_LAYOUT_MODEL` — default `qwen2.5:3b`; falls back to `OLLAMA_MODEL` if set.
- `INFOGRAPHIC_LAYOUT_TIMEOUT` — default 25 seconds.

The model must already be installed locally in Ollama. No cloud API, n8n, or remote service is used.

## Pipeline
`source text -> content analysis -> source/evidence attachment -> AI layout choice -> feasibility guardrails/fallback -> Pydantic schema -> source-grounding validation -> Jinja template -> HTML/PNG`

## Tests
`tests/test_layout_selection.py` tests the deterministic fallback and invalid-layout guardrail without starting Ollama. In the full project, adapt the import root to `app.infographic.layout_selection` and run:
`pytest tests/test_layout_selection.py -q`

## Current scope
This engine chooses among existing templates. Adding a new layout type requires implementing its schema/type support, view model, HTML template, and tests before adding it to `LAYOUTS`.
