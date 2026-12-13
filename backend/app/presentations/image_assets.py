"""Pictures of a deck (IMG-05): draw the slides' generated pictures and store them next to the deck file.

IMG-03 wrote the prompt of every picture into the slide (`slide.image.prompt`, no `asset_id`). This module asks the image
model (IMG-04) for each of them, writes the PNG into the deck's picture folder and sets `asset_id` / `origin` /
`attribution` on the slide. The renderer (IMG-02) then draws it through a FolderResolver on the same folder.

A picture is never a reason to fail a deck: when the model cannot draw one, the slide keeps its picture request (so it can
be tried again later), gets a warning, and is drawn without a picture. After two failures in a row the remaining
pictures are not tried (the GPU or the model is not usable, so every further try would only wait for the same error).

Resume (JOB-03): a slide whose `asset_id` file already exists is not drawn again, so a deck checkpoint taken after every
picture means a restart continues with the next one.
"""

import logging
import os
import uuid
from collections.abc import Callable, Collection
from pathlib import Path
from threading import Event

from app.llm.cancellation import raise_if_cancelled
from app.presentations.image_generator import ImageGenerationError, ImageGenerator
from app.presentations.schemas.slide_content import PresentationContent, SlideContent

log = logging.getLogger(__name__)

MAX_FAILURES_IN_A_ROW = 2


def needs_picture(slide: SlideContent, folder: Path) -> bool:
    """The slide asks for a generated picture that does not exist yet (no asset_id, or its file is gone)."""
    image = slide.image
    if image is None or image.mode != "generate" or not image.prompt or slide.is_placeholder:
        return False
    return not (image.asset_id and (folder / image.asset_id).is_file())


def _write_atomic(path: Path, data: bytes) -> None:
    """Write the file completely or not at all, so a crash never leaves a half picture that looks finished."""
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(data)
    os.replace(temporary, path)


def generate_images(
    deck: PresentationContent,
    *,
    generator: ImageGenerator,
    folder: Path,
    slide_numbers: Collection[int] | None = None,
    on_progress: Callable[[int, int], None] | None = None,
    on_image: Callable[[PresentationContent], None] | None = None,
    cancel_event: Event | None = None,
) -> PresentationContent:
    """A copy of `deck` in which every slide that asks for a picture has one.

    slide_numbers  only these slides (a single-slide regeneration); None = every slide.
    on_progress    called as (done, total) after each picture was tried.
    on_image       called with the whole deck after each picture, so the caller can store it (checkpoint).
    Cancellation propagates; the pictures finished so far stay on disk."""
    todo = [
        index
        for index, slide in enumerate(deck.slides)
        if (slide_numbers is None or slide.slide_number in slide_numbers) and needs_picture(slide, folder)
    ]
    if not todo:
        return deck
    folder.mkdir(parents=True, exist_ok=True)

    slides = list(deck.slides)
    failures = 0
    for done, index in enumerate(todo, start=1):
        raise_if_cancelled(cancel_event)
        slide = slides[index]
        problem = None
        if failures >= MAX_FAILURES_IN_A_ROW:
            problem = "an earlier picture failed in the same way, so it was not tried"
        else:
            try:
                data = generator.generate(slide.image.prompt, cancel_event=cancel_event)
            except ImageGenerationError as exc:
                failures += 1
                problem = str(exc)
                log.warning("Slide %s: no picture (%s)", slide.slide_number, exc)
            else:
                failures = 0
                name = f"slide{slide.slide_number}-{uuid.uuid4().hex[:8]}.png"
                _write_atomic(folder / name, data)
                image = slide.image.model_copy(
                    update={"asset_id": name, "origin": "generated", "attribution": generator.model_name}
                )
                slides[index] = slide.model_copy(update={"image": image})
        if problem is not None:
            note = f"Slide {slide.slide_number} ('{slide.title}'): the picture could not be generated ({problem})."
            slides[index] = slide.model_copy(update={"warnings": [*slide.warnings, note]})
        deck = deck.model_copy(update={"slides": list(slides)})
        if on_image:
            on_image(deck)
        if on_progress:
            on_progress(done, len(todo))
    return deck