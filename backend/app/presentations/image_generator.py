"""The image model (IMG-04): SD-Turbo through diffusers, behind one small interface.

Only this module knows about torch and diffusers, and it imports them when the model is first used, so the rest of the
application (and its tests) load without a GPU. IMG-05 asks for pictures through `ImageGenerator.generate`, which
returns PNG bytes, and calls `unload()` when a deck's pictures are done so the VRAM goes back to the LLM.

The model runs with guidance_scale 0.0 (that is what SD-Turbo is trained for): it ignores a negative prompt and does not
follow negations, which is why prompts/image.py and image_prompts.py only describe what IS in the picture.

The defaults come from benchmark_image_model.py on the target machine (RTX 2050, 4 GB):
offload  none       everything on the GPU: 0.5-1.1 s per picture, 3.0 GB of VRAM at 512 px
         model      1.8 GB of VRAM, a few seconds per picture
         sequential 0.6 GB of VRAM, 3-9 s per picture
         auto       (the default) starts with `none` and steps down to `model`, then `sequential`, whenever the GPU
                    runs out of memory (for example because the LLM still holds part of it), so a deck is never
                    refused for lack of VRAM.
"""

import gc
import io
import logging
import threading
from dataclasses import dataclass
from threading import Event
from typing import Optional, Protocol

from app.llm.cancellation import raise_if_cancelled

log = logging.getLogger(__name__)

MODEL_ID = "stabilityai/sd-turbo"
OFFLOAD_MODES = ("auto", "none", "model", "sequential")
AUTO_ORDER = ("none", "model", "sequential")  # fastest first, then less and less VRAM
MODEL_NAME = "SD-Turbo"  # the credit line under a generated picture (ImageSpec.attribution)


class ImageGenerationError(Exception):
    """The picture could not be generated (no GPU, model missing, out of memory ...). Never a reason to fail a deck."""


class ImageMemoryError(ImageGenerationError):
    """The GPU ran out of memory (the generator steps down to a lighter offload mode before giving up)."""


@dataclass(frozen=True)
class ImageModelConfig:
    model_id: str = MODEL_ID
    size: int = 512  # SD-Turbo's native size; width = height
    steps: int = 2  # 1 is the fastest, 2-4 adds a little detail
    offload: str = "auto"  # auto | none | model | sequential
    attention_slicing: bool = True
    seed: Optional[int] = None  # None = a different picture every time

    def __post_init__(self):
        if self.offload not in OFFLOAD_MODES:
            raise ValueError(f"offload must be one of {', '.join(OFFLOAD_MODES)}")
        if self.size < 256 or self.size % 8:
            raise ValueError("size must be at least 256 and a multiple of 8")
        if not 1 <= self.steps <= 8:
            raise ValueError("steps must be between 1 and 8")

    @classmethod
    def from_settings(cls, settings) -> "ImageModelConfig":
        """Read image_model_id / image_size / image_steps / image_offload / image_attention_slicing / image_seed
        from the application settings; a missing one keeps the default above."""
        defaults = cls()
        return cls(
            model_id=getattr(settings, "image_model_id", defaults.model_id),
            size=getattr(settings, "image_size", defaults.size),
            steps=getattr(settings, "image_steps", defaults.steps),
            offload=getattr(settings, "image_offload", defaults.offload),
            attention_slicing=getattr(settings, "image_attention_slicing", defaults.attention_slicing),
            seed=getattr(settings, "image_seed", defaults.seed),
        )


class ImageGenerator(Protocol):
    """What IMG-05 needs: a prompt in, PNG bytes out."""

    model_name: str

    def generate(self, prompt: str, *, seed: int | None = None, cancel_event: Event | None = None) -> bytes: ...

    def unload(self) -> None: ...


class SdTurboGenerator:
    """SD-Turbo on the GPU. One picture at a time (a lock), the model is loaded on first use and kept until unload()."""

    model_name = MODEL_NAME

    def __init__(self, config: ImageModelConfig | None = None):
        self.config = config or ImageModelConfig()
        self._modes = AUTO_ORDER if self.config.offload == "auto" else (self.config.offload,)
        self._index = 0  # which of self._modes is in use; it only moves towards less VRAM
        self._pipe = None
        self._lock = threading.Lock()

    @property
    def loaded(self) -> bool:
        return self._pipe is not None

    @property
    def offload(self) -> str:
        """The offload mode in use (or the one that will be tried first)."""
        return self._modes[self._index]

    def _load(self):
        try:
            import torch
            from diffusers import AutoPipelineForText2Image
        except ImportError as exc:
            raise ImageGenerationError(f"The image model needs torch and diffusers ({exc}).") from exc
        if not torch.cuda.is_available():
            raise ImageGenerationError("No CUDA GPU is available for the image model (is torch the CPU build?).")
        cfg = self.config
        mode = self.offload
        try:
            pipe = AutoPipelineForText2Image.from_pretrained(
                cfg.model_id,
                torch_dtype=torch.float16,
                variant="fp16",
                low_cpu_mem_usage=True,
                disable_mmap=True,
            )
            if mode == "sequential":
                pipe.enable_sequential_cpu_offload()
            elif mode == "model":
                pipe.enable_model_cpu_offload()
            else:
                pipe.to("cuda")
            if cfg.attention_slicing:
                pipe.enable_attention_slicing()
            pipe.set_progress_bar_config(disable=True)
        except torch.cuda.OutOfMemoryError as exc:
            self._release()
            raise ImageMemoryError(f"Not enough GPU memory to load the image model (offload={mode}).") from exc
        except Exception as exc:  # a missing download, a broken install: one clear error
            raise ImageGenerationError(f"The image model could not be loaded ({type(exc).__name__}: {exc}).") from exc
        log.info("Image model %s loaded (offload=%s, %sx%s, %s steps)", cfg.model_id, mode, cfg.size, cfg.size, cfg.steps)
        return pipe

    def generate(self, prompt: str, *, seed: int | None = None, cancel_event: Event | None = None) -> bytes:
        if not prompt or not prompt.strip():
            raise ImageGenerationError("The image prompt is empty.")
        with self._lock:
            while True:
                raise_if_cancelled(cancel_event)
                try:
                    return self._draw(prompt.strip(), seed, cancel_event)
                except ImageMemoryError:
                    if self._index + 1 >= len(self._modes):
                        raise  # already the lightest mode: the caller skips this picture
                    self._index += 1
                    log.warning("Image model out of GPU memory; trying offload=%s", self.offload)

    def _draw(self, prompt: str, seed: int | None, cancel_event: Event | None) -> bytes:
        if self._pipe is None:
            self._pipe = self._load()
        raise_if_cancelled(cancel_event)
        import torch

        seed = self.config.seed if seed is None else seed
        generator = torch.Generator("cpu").manual_seed(seed) if seed is not None else None
        try:
            image = self._pipe(
                prompt=prompt,
                num_inference_steps=self.config.steps,
                guidance_scale=0.0,
                height=self.config.size,
                width=self.config.size,
                generator=generator,
            ).images[0]
        except torch.cuda.OutOfMemoryError as exc:
            self._release()  # the next try starts from a clean GPU
            raise ImageMemoryError(
                f"The GPU ran out of memory while drawing the picture (offload={self.offload})."
            ) from exc
        except Exception as exc:
            raise ImageGenerationError(f"The picture could not be drawn ({type(exc).__name__}: {exc}).") from exc
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return buffer.getvalue()

    def _release(self) -> None:
        self._pipe = None
        gc.collect()
        try:
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except ImportError:
            pass

    def unload(self) -> None:
        """Free the model and its VRAM (call it when a deck's pictures are done, so the LLM can use the GPU again)."""
        with self._lock:
            self._release()


_generator: SdTurboGenerator | None = None
_generator_lock = threading.Lock()


def get_image_generator() -> ImageGenerator:
    """Single factory override point (like deck_generation.get_generator): one shared generator per process, because the
    model is large and must not be loaded twice."""
    global _generator
    with _generator_lock:
        if _generator is None:
            from app.core.config import settings

            _generator = SdTurboGenerator(ImageModelConfig.from_settings(settings))
        return _generator

