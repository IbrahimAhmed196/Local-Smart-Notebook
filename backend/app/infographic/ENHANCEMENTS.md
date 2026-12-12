# Topic-agnostic analysis + local image generation

## What changed
- Removed transport-specific extraction/validation assumptions. The analysis pipeline now accepts any source topic and chooses one of the existing render layouts.
- The model returns flexible textual/numeric metrics; Python attaches item IDs and source excerpts.
- Generic source-grounding checks verify citations and check numeric claims against cited evidence.
- Optional local SD-Turbo illustration is embedded into the infographic header. No online inference API is called.

## Existing endpoint
`POST /api/infographic/generate-image?format=png&with_illustration=false`

## Generate infographic + illustration
`POST /api/infographic/generate-image?format=png&with_illustration=true`
Upload a UTF-8 `.txt` file. The first image generation may download the model weights from Hugging Face. After weights are cached, inference is local; for a fully offline machine, pre-download/cache the model first.

## Install image dependencies (in the backend virtual environment)
```bash
pip install diffusers transformers accelerate safetensors pillow
# Install a PyTorch build compatible with your CUDA driver from the official PyTorch installer.
```

Model defaults to `stabilityai/sd-turbo`; override with `INFOGRAPHIC_IMAGE_MODEL` if using a locally cached compatible model directory. SD-Turbo is optional and loaded only when `with_illustration=true`. With 4–8 GB VRAM, sequential CPU offload is enabled to reduce VRAM pressure, at the cost of speed. CPU-only mode works but is slow.

## Notes
- Existing HTML/PNG templates and route defaults remain available.
- The model's image is illustrative, not evidence. All factual text and metrics remain sourced from the uploaded report.
- Supported infographic layouts remain `process`, `timeline`, `comparison`, and `statistics`; the subject itself is not restricted to transport.


## Editorial visual upgrade

The templates now use a stronger editorial cover, topic-color system, source-backed highlight strip, richer data cards, ranked bars with values and relative scale, and more consistent spacing/shadows. All labels and charts remain HTML/CSS rendered from validated data; the optional local diffusion model generates illustration artwork only. This is intentional: diffusion models often render text and numeric chart labels incorrectly, so factual content stays editable and source-linked.


## AI-driven layout selection
See `LAYOUT_SELECTION_ENGINE.md`. The local Ollama model selects one of the implemented templates, with deterministic feature scoring, feasibility guardrails, and an offline fallback.


## Type-specific visual storytelling
See `VISUAL_STORYTELLING_THEMES.md`. Process, timeline, comparison, and statistics now have distinct visual compositions. Each item has a topic-aware visual marker when no generated image is available; comparison adds shared numeric mini-charts, and statistics foregrounds KPI cards. Local SD-Turbo artwork is enabled by default on `/api/infographic/generate-image` and degrades gracefully to built-in visuals if unavailable.
