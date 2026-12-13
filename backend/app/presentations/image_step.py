"""Pictures for a presentation: choose slides, write prompts, make the image files.

Tracker tasks: IMG-03 (prompts from slide content), IMG-05 (generate and save the picture),
JOB-08 (one job at a time) and the checkpoint rule of JOB-03 for images.

This file only works on the deck JSON and a folder. It does not touch the database, so it is easy to test.
The renderer (pptx/images.py) already knows how to draw a picture, we only fill `slide.image`.
"""

from __future__ import annotations

import logging
import re
import threading
import zlib
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path
from threading import Event

from app.images.generator import ImageGenerator, size_for_placement, unload_ollama
from app.images.prompts import SlideInfo, ask_ollama, build_prompt
from app.llm.cancellation import raise_if_cancelled
from app.presentations.pptx.images import FolderResolver
from app.presentations.schemas.images import ImageSpec
from app.presentations.schemas.layouts import find_layout
from app.presentations.schemas.slide_content import PresentationContent, SlideContent

log = logging.getLogger(__name__)

DEFAULT_MAX_IMAGES = 6
IMAGE_CREDIT = ""  # shown under the picture as: AI-generated image (SD-Turbo)


class BusyError(RuntimeError):
    """Another job is already working on this presentation (the API turns this into HTTP 409)."""


# --------------------------------------------------------------------------- where the files live


def images_dir_for(pptx_path: str | Path) -> Path:
    """The folder next to the .pptx that holds its pictures: presentation_7.pptx -> presentation_7_images/"""
    path = Path(pptx_path)
    return path.with_name(path.stem + "_images")


def resolver_for(pptx_path: str | Path) -> FolderResolver:
    """What build_pptx(image_resolver=...) needs: asset id -> file inside the images folder."""
    return FolderResolver(images_dir_for(pptx_path))


# --------------------------------------------------------------------------- 1. choose slides


def can_show_image(slide: SlideContent) -> bool:
    layout = find_layout(slide.layout_type)
    return bool(layout and layout.supports_image)


def _switched_off(slide: SlideContent) -> bool:
    """The user (or the deck editor) set mode 'none' on purpose: leave this slide without a picture."""
    return slide.image is not None and slide.image.mode == "none"


def choose_slides(deck: PresentationContent, max_images: int = DEFAULT_MAX_IMAGES) -> list[SlideContent]:
    """Title, bullet and conclusion slides get a picture. Charts, tables, stat cards and the sources slide never do."""
    slides = sorted(deck.slides, key=lambda s: s.slide_number)
    chosen = [s for s in slides if can_show_image(s) and not _switched_off(s)]
    return chosen[:max_images]


def _placement(slide: SlideContent, side_number: int) -> str:
    """Bullet slides alternate left / right like the sample deck. Other layouts use their own default."""
    layout = find_layout(slide.layout_type)
    if layout.name == "bullet_points":
        return "left" if side_number % 2 == 0 else "right"
    return layout.default_image_placement


# --------------------------------------------------------------------------- 2. prompts (IMG-03)


def _slide_text(slide: SlideContent) -> str:
    parts = [slide.subtitle or ""] + [b.text for b in slide.bullets] + [b.text for b in slide.next_steps]
    return ". ".join(p for p in parts if p)


def plan_slide(
    slide: SlideContent,
    topic: str,
    *,
    placement: str | None = None,
    model: str | None = None,
    use_llm: bool = True,
    ask: Callable | None = None,
) -> None:
    """Give one slide an ImageSpec with a prompt and alt text. A prompt that is already there is kept
    (so a user's own prompt, or a run that is resumed, is never overwritten)."""
    old = slide.image
    if old is not None and old.mode == "generate" and old.prompt:
        if placement and not old.placement:
            slide.image = old.model_copy(update={"placement": placement})
        return

    if ask is None and model:
        def ask(messages):
            return ask_ollama(messages, model=model)

    kind = "title" if slide.layout_type == "title" else slide.layout_type
    info = SlideInfo(index=slide.slide_number, kind=kind, title=slide.title, text=_slide_text(slide))
    built = build_prompt(info, topic, use_llm, **({"ask": ask} if ask else {}))
    base = old.model_dump() if old is not None else {}
    base.update(
        mode="generate",
        prompt=built["prompt"],
        alt_text=built["alt_text"],
        placement=placement or base.get("placement"),
        attribution=IMAGE_CREDIT,
        asset_id=None,
    )
    slide.image = ImageSpec(**base)


def plan_images(
    deck: PresentationContent,
    topic: str,
    *,
    model: str | None = None,
    use_llm: bool = True,
    max_images: int = DEFAULT_MAX_IMAGES,
    ask: Callable | None = None,
) -> int:
    """Write the prompts for all chosen slides. Returns how many slides carry a picture plan."""
    side_number = 0
    count = 0
    for slide in choose_slides(deck, max_images):
        placement = _placement(slide, side_number)
        if find_layout(slide.layout_type).name == "bullet_points":
            side_number += 1
        plan_slide(slide, topic, placement=placement, model=model, use_llm=use_llm, ask=ask)
        count += 1
    return count


def release_llm(model: str | None) -> None:
    """Free the memory of the text model before the image model is loaded (never raises)."""
    if model:
        try:
            unload_ollama(model)
        except Exception:  # a failed unload must not stop the deck
            log.warning("could not unload %s from Ollama", model)


# --------------------------------------------------------------------------- 3. files (IMG-05)

_VARIATION = re.compile(r"_v(\d+)\.png$")


def asset_name(slide_number: int, variation: int = 0) -> str:
    return f"slide_{slide_number:02d}_v{variation}.png"


def variation_of(asset_id: str | None) -> int:
    match = _VARIATION.search(asset_id or "")
    return int(match.group(1)) if match else 0


def seed_for(presentation_id: int, slide_number: int, variation: int = 0) -> int:
    """The same slide always gets the same picture; a new variation changes the seed."""
    return zlib.crc32(f"{presentation_id}:{slide_number}:{variation}".encode()) % (2**31)


def generate_slide_image(
    slide: SlideContent,
    images_dir: Path,
    generator: ImageGenerator,
    presentation_id: int,
    *,
    variation: int | None = None,
) -> str:
    """Draw ONE picture, save it in the images folder, put its name in slide.image.asset_id. Returns the name."""
    spec = slide.image
    if spec is None or spec.mode != "generate" or not spec.prompt:
        raise ValueError("this slide has no image prompt")
    number = variation_of(spec.asset_id) if variation is None else variation
    name = asset_name(slide.slide_number, number)
    images_dir.mkdir(parents=True, exist_ok=True)

    picture = generator.generate(
        spec.prompt, seed_for(presentation_id, slide.slide_number, number), size_for_placement(spec.placement)
    )
    temporary = images_dir / (name + ".tmp")
    picture.convert("RGB").save(temporary, format="PNG")
    temporary.replace(images_dir / name)  # a half-written file is never seen as a finished picture

    slide.image = spec.model_copy(update={"asset_id": name})
    return name


def generate_images(
    deck: PresentationContent,
    images_dir: Path,
    generator: ImageGenerator,
    presentation_id: int,
    *,
    on_image: Callable[[int, int], None] | None = None,
    cancel_event: Event | None = None,
) -> list[str]:
    """Draw every planned picture, one at a time. A picture that already exists is skipped (checkpoint).

    A failed picture never stops the deck: the slide stays text-only and a message is returned.
    `on_image(done, total)` runs after each slide so the caller can save progress.
    """
    todo = [
        s
        for s in sorted(deck.slides, key=lambda s: s.slide_number)
        if s.image is not None and s.image.mode == "generate" and s.image.prompt
    ]
    failures: list[str] = []
    for done, slide in enumerate(todo, start=1):
        raise_if_cancelled(cancel_event)
        asset = slide.image.asset_id
        if not (asset and (images_dir / asset).is_file()):
            try:
                generate_slide_image(slide, images_dir, generator, presentation_id)
            except Exception as exc:
                log.exception("image for slide %s failed", slide.slide_number)
                message = f"Slide {slide.slide_number}: the picture could not be made ({type(exc).__name__}: {exc})"
                failures.append(message)
                slide.warnings.append(message)
        if on_image:
            on_image(done, len(todo))
    return failures


# --------------------------------------------------------------------------- 4. one job at a time (JOB-08)

_busy: set[int] = set()
_busy_lock = threading.Lock()


@contextmanager
def deck_job(presentation_id: int):
    """Only one picture/slide job may change a presentation at once. A second one gets BusyError (-> HTTP 409)."""
    with _busy_lock:
        if presentation_id in _busy:
            raise BusyError(f"Presentation {presentation_id} is already being changed. Try again in a moment.")
        _busy.add(presentation_id)
    try:
        yield
    finally:
        with _busy_lock:
            _busy.discard(presentation_id)
