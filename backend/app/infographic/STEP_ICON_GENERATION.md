# Local per-step AI icon generation

This adds locally generated icons to infographic items while preserving the existing analysis, Pydantic validation, layout selection, and rendering flow. The image-generation query flags are enabled by default on `/api/infographic/generate-image`; set them to `false` to skip diffusion inference.

## How it works

`source .txt -> Ollama analysis -> Pydantic validation -> type-specific visual layout -> local SD-Turbo artwork (when available) -> Jinja2 HTML -> PNG/HTML`

- Image inference uses `stabilityai/sd-turbo` through Diffusers; no online AI inference API is called.
- The model weights are downloaded/cached by Hugging Face the first time the model is used. After the weights are available locally, generation can run offline.
- Icons are generated sequentially at 384x384 to limit GPU memory use. The same prompt palette/style is used for every item.
- Generated PNGs are cached under `~/.local_smart_notebook/step_icons` by default. Matching icons are reused across runs. Set `INFOGRAPHIC_ICON_CACHE` to change the cache directory.
- Icons are embedded as data URLs so the resulting HTML/PNG is self-contained and does not need a static-file server.
- Every layout now includes a visible local HTML/CSS visual even when AI artwork is disabled or unavailable. AI-generated artwork enhances those visuals, and is enabled by default on `/generate-image`.
- If optional model dependencies or cached weights are unavailable, the endpoint logs a warning and continues with the built-in visuals instead of returning a text-only result.

## Install image dependencies

Install a PyTorch build appropriate for the local Windows/NVIDIA setup from the official PyTorch installation selector, then install:

```bash
pip install diffusers transformers accelerate safetensors pillow
```

For a 4-8 GB VRAM GPU, sequential CPU offload is enabled. It uses less VRAM but may be slow. On CPU-only systems it also works, but generation can be very slow. The first model download requires internet; subsequent inference can be local/offline.

## API usage

Generate and render a text report with one icon per item:

```http
POST /api/infographic/generate-image?format=png&with_step_icons=true
Content-Type: multipart/form-data
file: report.txt
```

Generate both a hero illustration and per-item icons:

```http
POST /api/infographic/generate-image?format=png&with_illustration=true&with_step_icons=true
```

To return HTML instead, use `format=html`. To skip AI image generation and use the built-in type-specific visuals, set both `with_illustration=false&with_step_icons=false`.

## Existing-plan rendering

`POST /api/infographic/render` also displays icons if each item's `icon_data_url` is already supplied in the submitted plan. The schema field is optional.

## Notes

- Generated art is decorative, not evidence. Text, metrics, source references, and factual validation remain unchanged.
- SD-Turbo does not guarantee true transparent backgrounds; icons use a consistent warm-cream background.
- If model loading fails, install compatible PyTorch/Diffusers dependencies and verify the model is cached. The infographic still renders with the built-in theme visuals.
