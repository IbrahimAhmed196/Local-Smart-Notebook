"""Background presentation execution, progress persistence, and failure recovery."""

import logging
from datetime import datetime
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.artifacts import manager as artifacts
from app.database import database
from app.database.models import Message, Presentation, PresentationStatus
from app.presentations import generator as deck_generation
from app.presentations import guard
from app.presentations.context.schemas import PresentationContext
from app.presentations.data import sources_from_documents
from app.presentations.image_prompts import BASE_STYLE, check_scene, clean_scene
from app.presentations.interfaces import GenerationSources
from app.presentations.rendering import image_folder, render_deck
from app.presentations.repository import selected_documents
from app.presentations.schemas.images import ImageSpec
from app.presentations.schemas.layouts import find_layout
from app.presentations.schemas.outline import PresentationOutlineResponse
from app.presentations.schemas.slide_content import PresentationContent, SlideContent

log = logging.getLogger(__name__)


def _touch(db: Session, p: Presentation, **fields) -> None:
    for key, value in fields.items():
        setattr(p, key, value)
    p.updated_at = datetime.utcnow()
    db.commit()


def _prepare(db, presentation_id):
    p = db.get(Presentation, presentation_id)
    if p is None or p.status != PresentationStatus.PENDING:
        return None

    _touch(db, p, status=PresentationStatus.RUNNING, stage="starting")
    documents = selected_documents(db, p.notebook, p.options.get("document_ids"))
    generator = deck_generation.get_generator()
    generator.prepare(notebook=p.notebook, options=p.options, documents=documents)
    return p, documents, generator


def _saved_context(p) -> PresentationContext | None:
    """The documents already extracted by an earlier run of this same row (resume, JOB-05)."""
    if not p.context:
        return None
    try:
        return PresentationContext.model_validate(p.context)
    except ValidationError:
        log.warning("Presentation %s: the stored context is unreadable, so it is extracted again", p.id)
        return None
 
 
def _read_context(db, p, generator, documents):
    _touch(db, p, stage="reading documents")
    return generator.read_context(
        documents,
        options=p.options,
        progress=lambda stage: _touch(db, p, stage=stage),  # "extracting 2/5"
        previous=_saved_context(p),
        # every finished document is saved at once, so a failure at document 3 keeps documents 1 and 2.
        on_document=lambda context: _touch(db, p, context=context.model_dump(mode="json")),
    )




def saved_outline(p) -> PresentationOutlineResponse | None:
    """The outline stored on this row by an earlier run (OUT-07), or None when there is none or it is unreadable.

    Single-slide regeneration (JOB-06) and resume (JOB-03) start from it. An outline stored before the image fields
    existed still loads (ImageSpec accepts the old {wanted, description} form)."""
    if not p.outline:
        return None
    try:
        return PresentationOutlineResponse.model_validate(p.outline)
    except ValidationError:
        log.warning("Presentation %s: the stored outline is unreadable", p.id)
        return None


def _outline(db, p, generator, sources):
    saved = saved_outline(p)
    if saved is not None:  # JOB-03: an earlier run of this row already planned the deck
        return saved
    _touch(db, p, stage="outline")
    outline = generator.outline(p.options, sources)
    # OUT-07: stored as soon as it exists, so a failure while writing slide 5 keeps the plan for all of them.
    _touch(db, p, outline=outline.model_dump(mode="json"))
    return outline


def saved_slides(p, outline: PresentationOutlineResponse) -> list[SlideContent]:
    """The slides an earlier run of this row finished and the outline still describes (JOB-03).

    A placeholder is not finished (it is written again), and a slide whose number or title no longer matches the outline
    belongs to another plan, so it is not reused either."""
    if not p.deck:
        return []
    try:
        deck = PresentationContent.model_validate(p.deck)
    except ValidationError:
        log.warning("Presentation %s: the stored deck is unreadable, so its slides are written again", p.id)
        return []
    titles = {item.slide_number: item.title for item in outline.slides}
    kept: dict[int, SlideContent] = {}
    for slide in deck.slides:
        if not slide.is_placeholder and titles.get(slide.slide_number) == slide.title:
            kept.setdefault(slide.slide_number, slide)
    return list(kept.values())


def _checkpoint_slides(db, p, outline, slides) -> None:
    """Store the deck as it is now, so that a failure at slide 5 keeps slides 1 to 4 (a partial deck is a valid deck)."""
    deck = PresentationContent(
        presentation_title=outline.presentation_title,
        target_audience=outline.target_audience,
        slides=list(slides),
        warnings=outline.warnings,
    )
    _touch(db, p, deck=deck.model_dump(mode="json"))


def _write_slides(db, p, generator, sources, outline):
    previous = saved_slides(p, outline)
    _touch(db, p, stage=f"content {len(previous)}/{len(outline.slides)}")
    return generator.write_slides(
        p.options,
        sources,
        outline,
        progress=lambda stage: _touch(db, p, stage=stage),
        previous=previous,
        on_slide=lambda slide, slides: _checkpoint_slides(db, p, outline, slides),
    )


def _draw_images(db, p, generator, deck):
    """IMG-05: draw the pictures of the slides. Each finished picture is stored with the deck at once (JOB-03), so a
    restart continues with the next one; a picture that cannot be drawn only adds a warning to its slide."""
    if p.options.get("image_mode") != "generate":
        return deck
    return generator.draw_images(
        deck,
        folder=Path(artifacts.resolve(image_folder(p))),
        progress=lambda done, count: _touch(db, p, stage=f"images {done}/{count}"),
        on_image=lambda current: _touch(db, p, deck=current.model_dump(mode="json")),
    )
def _render(db, p, deck):
    _touch(db, p, stage="rendering", deck=deck.model_dump(mode="json"))
    return render_deck(p, deck)


def _sync_chat_message(db: Session, p: Presentation, text: str) -> None:
    msg_id = (p.options or {}).get("assistant_message_id")
    if not msg_id:
        return
    try:
        msg = db.get(Message, int(msg_id))
        if msg is not None:
            msg.content = text
    except (TypeError, ValueError):
        return


def _finish(db, p, relative):
    deck_data = p.deck if isinstance(p.deck, dict) else {}
    deck_title = deck_data.get("presentation_title") or p.title
    slide_count = len(deck_data.get("slides") or [])
    summary = (
        f'Presentation **{deck_title}** ({slide_count} slides) is ready.'
        if slide_count
        else f'Presentation **{deck_title}** is ready.'
    )
    _sync_chat_message(db, p, summary)
    _touch(
        db,
        p,
        status=PresentationStatus.COMPLETED,
        stage="done",
        file_path=relative,
        error=None,
    )


def _fail(db, presentation_id, exc):
    db.rollback()
    p = db.get(Presentation, presentation_id)
    if p is not None:
        message = deck_generation.generation_error_message(exc)
        _sync_chat_message(db, p, f"Presentation generation failed: {message[:300]}")
        _touch(db, p, status=PresentationStatus.FAILED, error=message[:500])


def run_generation(presentation_id: int) -> None:
    """Run the generation of one presentation, unless another operation already holds it (JOB-08).

    The guard is taken OUTSIDE the failure handling on purpose: a refused second start must not mark the row FAILED."""
    try:
        with guard.exclusive(presentation_id, "generation"):
            _run_generation(presentation_id)
    except guard.PresentationBusy:
        log.warning("Presentation %s: a generation was requested while it is busy; ignored", presentation_id)


def _run_generation(presentation_id: int) -> None:
    """Execute the stages using a dedicated worker-owned database session."""
    db = database.SessionLocal()
    try:
        prepared = _prepare(db, presentation_id)
        if prepared is None:
            return

        p, documents, generator = prepared
        sources = _read_context(db, p, generator, documents)
        outline = _outline(db, p, generator, sources)
        deck = _write_slides(db, p, generator, sources, outline)
        deck = _draw_images(db, p, generator, deck)
        relative = _render(db, p, deck)
        _finish(db, p, relative)
    except Exception as exc:
        log.exception("Presentation %s failed", presentation_id)
        _fail(db, presentation_id, exc)
    finally:
        db.close()


class SlideRegenerationError(Exception):
    """The slide cannot be regenerated (nothing was changed)."""


def replace_slide(deck: PresentationContent, new: SlideContent) -> PresentationContent:
    """A copy of `deck` where the slide with the same slide_number is `new` (order and the other slides unchanged)."""
    slides = list(deck.slides)
    for index, slide in enumerate(slides):
        if slide.slide_number == new.slide_number:
            slides[index] = new
            return deck.model_copy(update={"slides": slides})
    raise SlideRegenerationError(f"The deck has no slide {new.slide_number}.")


def regenerate_slide(presentation_id: int, slide_number: int, *, expected_updated_at: datetime | None = None) -> None:
    """JOB-06: write ONE slide of a finished deck again and draw the deck again.

    It starts from what the first run stored: the outline (OUT-07), the extracted context (CTX-07) and the deck. Only
    the chosen slide changes; if anything fails the stored deck and file are left as they were and the error is raised.

    JOB-08: the presentation is held for the whole run (guard.edit_guard), so no edit and no other regeneration or
    generation can write it meanwhile. PresentationBusy / PresentationConflict (409) are raised before anything starts;
    `expected_updated_at` is the optional token of the client that asked."""
    db = database.SessionLocal()
    try:
        with guard.edit_guard(
            db, presentation_id, f"regenerate slide {slide_number}", expected_updated_at=expected_updated_at
        ) as p:
            _regenerate_slide(db, p, slide_number)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _regenerate_slide(db, p, slide_number: int) -> None:
    """The work of regenerate_slide, run while the presentation is held and `p` is freshly loaded."""
    outline = saved_outline(p)
    context = _saved_context(p)
    if outline is None or context is None or not p.deck:
        raise SlideRegenerationError("The presentation has no saved outline, context or deck to start from.")
    try:
        deck = PresentationContent.model_validate(p.deck)
    except ValidationError as exc:
        raise SlideRegenerationError("The stored deck is unreadable.") from exc
    old = next((s for s in deck.slides if s.slide_number == slide_number), None)
    if old is None:
        raise SlideRegenerationError(f"The deck has no slide {slide_number}.")

    documents = selected_documents(db, p.notebook, p.options.get("document_ids"))
    generator = deck_generation.get_generator()
    generator.prepare(notebook=p.notebook, options=p.options, documents=documents)
    sources = GenerationSources(context=context, data_files=sources_from_documents(documents))

    new = generator.write_slide(p.options, sources, outline, slide_number, previous=old)
    deck = replace_slide(deck, new)
    deck = generator.draw_images(  # IMG-05: the new slide's picture request has a prompt and no file yet
        deck, folder=Path(artifacts.resolve(image_folder(p))), slide_numbers={slide_number}
    )
    # Draw first, store second: a render failure must not leave a deck that no file matches.
    relative = render_deck(p, deck)
    _touch(db, p, deck=deck.model_dump(mode="json"), file_path=relative)


def _stored_deck(p) -> PresentationContent:
    if not p.deck:
        raise SlideRegenerationError("The presentation has no deck yet.")
    try:
        return PresentationContent.model_validate(p.deck)
    except ValidationError as exc:
        raise SlideRegenerationError("The stored deck is unreadable.") from exc


def _slide_of(deck: PresentationContent, slide_number: int) -> SlideContent:
    slide = next((s for s in deck.slides if s.slide_number == slide_number), None)
    if slide is None:
        raise SlideRegenerationError(f"The deck has no slide {slide_number}.")
    return slide


def _delete_asset(folder: Path, asset_id: str | None) -> None:
    """Delete a picture file of this deck. The asset id comes from the deck JSON, which a user can edit, so only a file
    inside the deck's own picture folder is ever deleted."""
    if not asset_id:
        return
    root = folder.resolve()
    try:
        path = (root / asset_id).resolve()
    except (OSError, ValueError):
        return
    if root in path.parents and path.is_file():
        try:
            path.unlink()
        except OSError:
            log.warning("Could not delete the picture %s", path)


def regenerate_slide_image(
    presentation_id: int,
    slide_number: int,
    *,
    prompt: str | None = None,
    expected_updated_at: datetime | None = None,
) -> None:
    """IMG-11: draw a NEW picture for one slide and draw the deck again. No language-model call.

    prompt  a short English description written by the user (it goes through the same checks as a generated one and gets
            the same style words); None = the slide's own prompt again, which gives a different picture.
    Nothing changes when the picture cannot be drawn: the old picture and file stay."""
    db = database.SessionLocal()
    try:
        with guard.edit_guard(
            db, presentation_id, f"regenerate image {slide_number}", expected_updated_at=expected_updated_at
        ) as p:
            deck = _stored_deck(p)
            slide = _slide_of(deck, slide_number)
            layout = find_layout(slide.layout_type)
            if layout is None or not layout.supports_image or slide.is_placeholder:
                raise SlideRegenerationError(f"The '{slide.layout_type}' layout of slide {slide_number} cannot show a picture.")
            old = slide.image
            scene = clean_scene(prompt) if prompt else ""
            if scene:
                problems = check_scene(scene)
                if problems:
                    raise SlideRegenerationError("The picture prompt cannot be used: " + " ".join(problems))
                text = f"{scene}, {BASE_STYLE}"
            elif old is not None and old.prompt:
                text = old.prompt
            else:
                raise SlideRegenerationError("Write a prompt: this slide has no picture to draw again.")
            spec = ImageSpec(
                mode="generate",
                prompt=text,
                alt_text=None if scene or old is None else old.alt_text,
                caption=old.caption if old is not None else None,
                placement=old.placement if old is not None else None,
            )
            folder = Path(artifacts.resolve(image_folder(p)))
            generator = deck_generation.get_generator()
            drawn = generator.draw_images(
                replace_slide(deck, slide.model_copy(update={"image": spec})), folder=folder, slide_numbers={slide_number}
            )
            new = _slide_of(drawn, slide_number)
            if new.image is None or not new.image.asset_id:
                raise SlideRegenerationError(new.warnings[-1] if new.warnings else "The picture could not be generated.")
            relative = render_deck(p, drawn)
            _touch(db, p, deck=drawn.model_dump(mode="json"), file_path=relative)
            _delete_asset(folder, old.asset_id if old is not None else None)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def remove_slide_image(
    presentation_id: int, slide_number: int, *, expected_updated_at: datetime | None = None
) -> None:
    """IMG-11: take the picture off one slide, draw the deck again and delete the picture file."""
    db = database.SessionLocal()
    try:
        with guard.edit_guard(
            db, presentation_id, f"remove image {slide_number}", expected_updated_at=expected_updated_at
        ) as p:
            deck = _stored_deck(p)
            slide = _slide_of(deck, slide_number)
            if slide.image is None:
                raise SlideRegenerationError(f"Slide {slide_number} has no picture.")
            deck = replace_slide(deck, slide.model_copy(update={"image": None}))
            relative = render_deck(p, deck)
            _touch(db, p, deck=deck.model_dump(mode="json"), file_path=relative)
            _delete_asset(Path(artifacts.resolve(image_folder(p))), slide.image.asset_id)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def fail_interrupted_jobs() -> int:
    """Preserve the existing restart policy until the job-status tasks replace it."""
    db = database.SessionLocal()
    try:
        stuck = (
            db.query(Presentation)
            .filter(
                Presentation.status.in_(
                    [
                        PresentationStatus.PENDING,
                        PresentationStatus.RUNNING,
                    ]
                )
            )
            .all()
        )
        for p in stuck:
            _sync_chat_message(
                db,
                p,
                "Presentation generation was interrupted by a server restart.",
            )
            _touch(
                db,
                p,
                status=PresentationStatus.FAILED,
                error="Interrupted by a server restart.",
            )
        return len(stuck)
    finally:
        db.close()

