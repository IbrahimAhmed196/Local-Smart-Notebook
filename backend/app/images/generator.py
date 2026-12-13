"""Image generation helpers: SD-Turbo, a placeholder generator, cropping and
Ollama unloading. Heavy libraries (torch, diffusers) are imported lazily so the
backend still starts when they are not installed."""
from __future__ import annotations

import json
import os
import threading
import urllib.error
import urllib.request
from typing import Protocol

from PIL import Image, ImageDraw

from app.core.config import settings

MODEL_ID = os.getenv("IMAGE_MODEL_ID", "stabilityai/sd-turbo")
OLLAMA_HOST = os.getenv("OLLAMA_HOST", settings.ollama_base_url)
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", settings.presentation_model)
# "sequential" = lowest memory (what test.py uses); "none" = keep the model on the GPU
IMAGE_OFFLOAD = os.getenv("IMAGE_OFFLOAD", "sequential")

# Process-wide lock: only one image is ever generated at a time.
IMAGE_LOCK = threading.Lock()


class ImageGenerator(Protocol):
    def generate(self, prompt: str, seed: int, size: tuple[int, int]) -> Image.Image: ...


class SDTurboGenerator:
    """Loads stabilityai/sd-turbo once and reuses it. Settings mirror test.py."""

    def __init__(self, model_id: str = MODEL_ID, offload: str = IMAGE_OFFLOAD):
        self.model_id = model_id
        self.offload = offload
        self._pipe = None

    def _load(self):
        if self._pipe is None:
            import torch
            from diffusers import AutoPipelineForText2Image

            pipe = AutoPipelineForText2Image.from_pretrained(
                self.model_id,
                torch_dtype=torch.float16,
                variant="fp16",
                low_cpu_mem_usage=True,
                disable_mmap=True,
            )
            if self.offload == "sequential":
                pipe.enable_sequential_cpu_offload()
            else:
                pipe.to("cuda")
            pipe.enable_attention_slicing()
            self._pipe = pipe
        return self._pipe

    def generate(self, prompt: str, seed: int, size: tuple[int, int] = (512, 512)) -> Image.Image:
        import torch

        with IMAGE_LOCK:
            pipe = self._load()
            generator = torch.Generator("cpu").manual_seed(seed)
            return pipe(
                prompt=prompt,
                num_inference_steps=2,
                guidance_scale=0.0,  # negative prompts have no effect at 0.0
                width=size[0],
                height=size[1],
                generator=generator,
            ).images[0]


class PlaceholderGenerator:
    """Instant, GPU-free stand-in used for tests and dry runs (no text drawn)."""

    def generate(self, prompt: str, seed: int, size: tuple[int, int] = (512, 512)) -> Image.Image:
        w, h = size
        r, g, b = (seed * 37) % 160 + 40, (seed * 91) % 160 + 40, (seed * 53) % 160 + 60
        img = Image.new("RGB", size, (r, g, b))
        draw = ImageDraw.Draw(img)
        for i in range(0, h, 8):
            shade = int(60 * i / h)
            draw.rectangle([0, i, w, i + 8], fill=(min(r + shade, 255), min(g + shade, 255), min(b + shade, 255)))
        draw.ellipse([w * 0.25, h * 0.2, w * 0.75, h * 0.7], outline=(255, 255, 255), width=6)
        return img


def crop_to_fill(img: Image.Image, width: float, height: float) -> Image.Image:
    """Center-crop so the image has the aspect ratio of a width x height slot."""
    target = width / height
    w, h = img.size
    if w / h > target:
        new_w = int(round(h * target))
        x = (w - new_w) // 2
        return img.crop((x, 0, x + new_w, h))
    new_h = int(round(w / target))
    y = (h - new_h) // 2
    return img.crop((0, y, w, y + new_h))


def unload_ollama(model: str = OLLAMA_MODEL, host: str = OLLAMA_HOST) -> bool:
    """Ask Ollama to free the model's memory before the image model runs."""
    body = json.dumps({"model": model, "keep_alive": 0}).encode("utf-8")
    req = urllib.request.Request(
        f"{host}/api/generate", data=body, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=30):
            return True
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


# ---------------------------------------------------------------------------
# Used by the presentation job (app/presentations/image_step.py)
# ---------------------------------------------------------------------------

_shared_generator: ImageGenerator | None = None


def get_image_generator() -> ImageGenerator:
    """One factory for the job and for tests (same idea as get_generator() for the deck).

    IMAGE_GENERATOR=sdturbo (default) draws real pictures.
    IMAGE_GENERATOR=placeholder draws instant coloured pictures without a GPU.
    The model is created once, so it is loaded into memory only once.
    """
    global _shared_generator
    if _shared_generator is None:
        if os.getenv("IMAGE_GENERATOR", "sdturbo").lower() == "placeholder":
            _shared_generator = PlaceholderGenerator()
        else:
            _shared_generator = SDTurboGenerator()
    return _shared_generator


def size_for_placement(placement: str | None) -> tuple[int, int]:
    """Wide pictures for full-slide backgrounds, square pictures for the rest.
    The renderer crops the picture to fit its box, so these sizes only decide the quality."""
    if placement in ("background", "full"):
        return (640, 384)
    return (512, 512)
