"""Changing one slide of a finished presentation (tracker: IMG-11, JOB-06, JOB-08).

The API routes call these functions. They check that the presentation is not busy, change the deck JSON,
draw the .pptx again and save. They raise:
    BusyError   -> answer HTTP 409
    ValueError  -> answer HTTP 404 or 422 (the message says what is wrong)
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.artifacts import manager as artifacts
from app.database.models import Presentation, PresentationStatus
from app.images import generator as image_generation
from app.presentations import generator as deck_generation
from app.presentations import image_step
from app.presentations.image_step import BusyError
from app.presentations.rendering import render_deck
from app.presentations.repository import selected_documents
from app.presentations.runner import _saved_context, _state
from app.presentations.schemas.images import ImageSpec
from app.presentations.schemas.outline import PresentationOutlineResponse
from app.presentations.schemas.slide_content import PresentationContent, SlideContent
from app.presentations.slide_content_agent import generate_slide_content


# --------------------------------------------------------------------------- JOB-08 guards


def ensure_idle(p: Presentation) -> None:
    """Refuse to change a presentation while its generation job is still running."""
    if p.status in (PresentationStatus.RUNNING, PresentationStatus.PENDING):
        raise BusyError(f"Presentation {p.id} is still being generated.")


def deck_version(p: Presentation) -> int:
    """Counts every change of the deck. A client that sends an older number has stale data (reply 409)."""
    return int((p.options or {}).get("_state", {}).get("deck_version", 0))


def check_version(p: Presentation, client_version: int | None) -> None:
    if client_version is not None and client_version != deck_version(p):
        raise BusyError("The deck was changed by someone else. Reload it and try again.")


def bump_version(db: Session, p: Presentation) -> None:
    """Call after the deck was changed by PUT /deck so the next stale client is refused."""
    p.options = {**(p.options or {}), "_state": {**_state(p), "deck_version": deck_version(p) + 1}}
    p.updated_at = datetime.utcnow()
    db.commit()


def _save(db: Session, p: Presentation, deck: PresentationContent) -> None:
    """Draw the .pptx again and save the deck with a new version number."""
    state = {**_state(p), "deck_version": deck_version(p) + 1}
    p.deck = deck.model_dump(mode="json")
    p.options = {**(p.options or {}), "_state": state}
    p.file_path = render_deck(p, deck)
    p.updated_at = datetime.utcnow()
    db.commit()


def _load(p: Presentation) -> PresentationContent:
    if not p.deck:
        raise ValueError("This presentation has no deck yet.")
    return PresentationContent.model_validate(p.deck)


def _find(deck: PresentationContent, slide_number: int) -> SlideContent:
    for slide in deck.slides:
        if slide.slide_number == slide_number:
            return slide
    raise ValueError(f"Slide {slide_number} does not exist.")


# --------------------------------------------------------------------------- IMG-11: one picture


def regenerate_slide_image(
    db: Session,
    p: Presentation,
    slide_number: int,
    *,
    new_variation: bool = True,
    prompt: str | None = None,
    enabled: bool | None = None,
    placement: str | None = None,
    use_llm: bool = True,
    generator=None,
) -> PresentationContent:
    """Per-slide picture controls.

    enabled=False   remove the picture from this slide      enabled=True  make sure it has one
    prompt=...      use the user's own prompt              placement=...  right | left | top | full | background
    new_variation   True = a different picture, False = redraw the same one (same seed)
    """
    ensure_idle(p)
    with image_step.deck_job(p.id):
        deck = _load(p)
        slide = _find(deck, slide_number)
        if not image_step.can_show_image(slide):
            raise ValueError(f"The '{slide.layout_type}' layout can not show a picture.")

        if enabled is False:
            slide.image = (slide.image or ImageSpec()).model_copy(update={"mode": "none"})
            _save(db, p, deck)
            return deck

        if slide.image is None or slide.image.mode != "generate":
            slide.image = None  # switched on (again): a fresh prompt is planned below
        if prompt:  # the user's own prompt wins; plan_slide keeps it
            base = slide.image.model_dump() if slide.image else {}
            base.update(mode="generate", prompt=prompt.strip(), asset_id=None)
            base["alt_text"] = base.get("alt_text") or f"Illustration for the slide '{slide.title}'"
            slide.image = ImageSpec(**base)
        topic = (p.options or {}).get("topic") or deck.presentation_title
        model = getattr(getattr(generator, "client", None), "model_name", None)
        image_step.plan_slide(slide, topic, placement=placement, model=model, use_llm=use_llm)
        if placement:
            slide.image = slide.image.model_copy(update={"placement": placement})

        old = slide.image.asset_id
        variation = image_step.variation_of(old) + (1 if new_variation or prompt else 0)
        image_step.generate_slide_image(
            slide,
            _images_dir(p),
            generator or image_generation.get_image_generator(),
            p.id,
            variation=variation,
        )
        _save(db, p, deck)
        return deck


def _images_dir(p: Presentation):
    return image_step.images_dir_for(artifacts.resolve(artifacts.presentation_file(p.notebook_id, p.id)))


# --------------------------------------------------------------------------- JOB-06: one slide (text)


def regenerate_slide(db: Session, p: Presentation, slide_number: int, *, generator=None) -> PresentationContent:
    """Write ONE slide again from the stored outline (OUT-07) and draw the deck again. Other slides do not change.
    The slide keeps its picture setting."""
    ensure_idle(p)
    raw = _state(p).get("outline")
    if not raw:
        raise ValueError("This presentation has no saved outline. Generate the whole deck again.")
    outline = PresentationOutlineResponse.model_validate(raw)
    item = next((s for s in outline.slides if s.slide_number == slide_number), None)
    if item is None:
        raise ValueError(f"Slide {slide_number} is not in the outline.")

    with image_step.deck_job(p.id):
        deck = _load(p)
        generator = generator or deck_generation.get_generator()
        documents = selected_documents(db, p.notebook, (p.options or {}).get("document_ids"))
        generator.prepare(notebook=p.notebook, options=p.options, documents=documents)
        sources = generator.read_context(documents, options=p.options, previous=_saved_context(p))
        chunks = deck_generation.chunks_for_slide(generator.context_provider, sources.context)(item)

        new_slide = generate_slide_content(
            item,
            presentation_title=outline.presentation_title,
            audience=outline.target_audience,
            style=(p.options or {}).get("style"),
            user_request=(p.options or {}).get("topic", ""),
            chunks=chunks,
            data_files=sources.data_files,
            client=generator.client,
        )
        old = _find(deck, slide_number)
        if old.image is not None and image_step.can_show_image(new_slide):
            new_slide.image = old.image  # keep the picture the user already has
        deck.slides = [new_slide if s.slide_number == slide_number else s for s in deck.slides]
        _save(db, p, deck)
        return deck
