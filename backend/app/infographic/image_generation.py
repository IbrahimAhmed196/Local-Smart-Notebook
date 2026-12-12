"""Optional local diffusion illustrations for hero banners and step cards.

Supports local Diffusers models via INFOGRAPHIC_IMAGE_MODEL:
  - stabilityai/sd-turbo (default, fastest on 4-6 GB VRAM)
  - stabilityai/sdxl-turbo (sharper editorial vector quality on 6-8 GB VRAM)
  - black-forest-labs/FLUX.1-schnell (highest quality when VRAM permits)

Generated assets are cached on disk and embedded as data URLs for self-contained HTML.
"""
from __future__ import annotations

import base64
import hashlib
import io
import os
from pathlib import Path
from PIL import Image

MODEL_ID = os.getenv("INFOGRAPHIC_IMAGE_MODEL", "stabilityai/sdxl-turbo")
CACHE_DIR = Path(os.getenv("INFOGRAPHIC_ICON_CACHE", Path.home() / ".local_smart_notebook" / "step_icons"))
_pipe = None

# Unified editorial flat-isometric vector style lock; color clause adapts dynamically per theme.
STYLE_LOCK = (
    "clean flat isometric vector illustration, modern editorial infographic style, "
    "crisp thin dark navy outlines, soft pastel blues teals and warm whites, "
    "balanced uncluttered composition, smooth vector shading, "
    "no text, no words, no letters, no numbers, no labels, no watermark"
)


def _style_lock(theme: str | None = None) -> tuple[str, str]:
    """Return (style_prompt, theme_key) matching the active infographic color palette."""
    if not theme:
        return STYLE_LOCK, "default"
    try:
        from app.infographic.themes import get_theme
        palette = get_theme(theme)
        style = (
            "clean flat isometric vector illustration, modern editorial infographic style, "
            f"{palette.art_palette}, "
            "balanced uncluttered composition, smooth vector shading, "
            "no text, no words, no letters, no numbers, no labels, no watermark"
        )
        return style, palette.name
    except Exception:
        return STYLE_LOCK, "default"

HERO_SIZE = (768, 432)   # 16:9 widescreen hero banner
STEP_SIZE = (512, 288)   # 16:9 widescreen card banner


def _inference_params(model_id: str) -> tuple[int, float]:
    lower = model_id.lower()
    if "flux" in lower and "schnell" in lower:
        return 4, 0.0
    if "sdxl-turbo" in lower or "sd-turbo" in lower or "turbo" in lower:
        return 2, 0.0
    if "lcm" in lower:
        return 4, 1.5
    return 20, 7.0


def _pipeline():
    global _pipe
    if _pipe is not None:
        return _pipe
    try:
        import torch
        from diffusers import AutoPipelineForText2Image
    except ImportError as exc:
        raise RuntimeError(
            "Local image generation dependencies missing. Install diffusers, transformers, "
            "accelerate, safetensors, Pillow, and a compatible PyTorch build."
        ) from exc

    dtype = torch.float16 if torch.cuda.is_available() else torch.float32
    kwargs = {"torch_dtype": dtype, "use_safetensors": True}
    if dtype == torch.float16 and "flux" not in MODEL_ID.lower():
        kwargs["variant"] = "fp16"
    try:
        pipe = AutoPipelineForText2Image.from_pretrained(MODEL_ID, **kwargs)
    except Exception:
        kwargs.pop("variant", None)
        pipe = AutoPipelineForText2Image.from_pretrained(MODEL_ID, **kwargs)

    if torch.cuda.is_available():
        pipe.enable_sequential_cpu_offload()
    else:
        if hasattr(pipe, "enable_attention_slicing"):
            pipe.enable_attention_slicing()
        pipe.to("cpu")
    _pipe = pipe
    return _pipe


def _to_data_url(image: Image.Image, fmt: str = "PNG") -> str:
    buffer = io.BytesIO()
    image.save(buffer, format=fmt, optimize=True)
    mime = "image/png" if fmt.upper() == "PNG" else "image/jpeg"
    return f"data:{mime};base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def _normalize_size(size: int | tuple[int, int]) -> tuple[int, int]:
    if isinstance(size, (tuple, list)) and len(size) == 2:
        w, h = int(size[0]), int(size[1])
    else:
        w = h = int(size)
    # Diffusion models require multiples of 8.
    return max(64, (w // 8) * 8), max(64, (h // 8) * 8)


def _render_cached(prompt: str, cache_key: str, size: int | tuple[int, int] = STEP_SIZE) -> str:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_path = CACHE_DIR / f"{cache_key}.png"
    if cache_path.exists():
        return _to_data_url(Image.open(cache_path).convert("RGB"), "PNG")

    width, height = _normalize_size(size)
    steps, guidance = _inference_params(MODEL_ID)
    image = _pipeline()(
        prompt=prompt,
        num_inference_steps=steps,
        guidance_scale=guidance,
        width=width,
        height=height,
    ).images[0]
    image = image.convert("RGB")
    image.save(cache_path, format="PNG", optimize=True)
    return _to_data_url(image, "PNG")


def generate_illustration(title: str, subtitle: str = "", topic: str = "", theme: str | None = None) -> str:
    """Generate a cohesive 16:9 widescreen hero illustration as a self-contained data URL."""
    style, theme_key = _style_lock(theme)
    prompt = (
        f"Wide isometric editorial scene illustrating {title}. {subtitle}. {topic}. "
        f"{style}"
    )[:750]
    key = hashlib.sha256((MODEL_ID + f"|hero-16x9|{theme_key}|" + prompt).encode("utf-8")).hexdigest()[:24]
    return _render_cached(prompt, "hero_" + key, HERO_SIZE)


def generate_step_icon(title: str, description: str = "", topic: str = "", theme: str | None = None) -> str:
    """Generate one consistent-style 16:9 illustration for an infographic item."""
    style, theme_key = _style_lock(theme)
    subject = f"{title}. {description}. Topic: {topic}".strip()
    prompt = (
        "Wide horizontal infographic scene depicting: " + subject + ". "
        f"{style}"
    )[:900]
    key = hashlib.sha256((MODEL_ID + f"|step-16x9|{theme_key}|" + prompt).encode("utf-8")).hexdigest()[:24]
    return _render_cached(prompt, "step_" + key, STEP_SIZE)


def generate_step_icons(plan, *, overwrite: bool = False, theme: str | None = None) -> int:
    """Attach a locally generated widescreen illustration to every item in a validated InfographicPlan.

    Returns the number of illustrations generated (cache hits are not counted). Items are processed
    sequentially to avoid exhausting 4-8 GB GPU memory.
    """
    style, theme_key = _style_lock(theme or getattr(plan, "theme", None))
    generated = 0
    for item in plan.items:
        if item.icon_data_url and not overwrite:
            continue
        prompt = (
            "Wide horizontal infographic scene depicting: "
            f"{item.title}. {item.description}. Topic: {plan.title}. {plan.subtitle}. "
            f"{style}"
        )[:900]
        key = hashlib.sha256((MODEL_ID + f"|step-16x9|{theme_key}|" + prompt).encode("utf-8")).hexdigest()[:24]
        cache_path = CACHE_DIR / f"step_{key}.png"
        was_cached = cache_path.exists()
        item.icon_data_url = _render_cached(prompt, "step_" + key, STEP_SIZE)
        if not was_cached:
            generated += 1
    return generated
