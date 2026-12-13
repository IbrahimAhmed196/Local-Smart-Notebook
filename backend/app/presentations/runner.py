"""Background presentation execution, progress persistence, and failure recovery."""

import logging
from datetime import datetime

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.artifacts import manager as artifacts
from app.database import database
from app.artifacts import manager as artifacts
from app.database import database
from app.database.models import Message, Presentation, PresentationStatus
from app.images import generator as image_generation
from app.presentations import generator as deck_generation
from app.presentations import image_step
from app.presentations.context.schemas import PresentationContext
from app.presentations.rendering import render_deck
from app.presentations import generator as deck_generation
from app.presentations import image_step
from app.presentations.context.schemas import PresentationContext
from app.presentations.rendering import render_deck
from app.presentations.repository import selected_documents
from app.presentations.schemas.outline import PresentationOutlineResponse
from app.presentations.schemas.slide_content import PresentationContent

log = logging.getLogger(__name__)


def _touch(db: Session, p: Presentation, **fields) -> None:
    for key, value in fields.items():
        setattr(p, key, value)
    p.updated_at = datetime.utcnow()
    db.commit()


# --- OUT-07 / JOB-03: what the job has already finished -------------------------------------------------------------
# Stored inside the `options` JSON as options["_state"] so no new database column is needed yet.
#   _state = {"phase": "outline" | "slides" | "images", "outline": {...}}
# The deck itself is already saved in the `deck` column after the slides and after every picture.
# When you add real columns later (outline, checkpoint), only these three small functions change.


def _state(p) -> dict:
    return dict((p.options or {}).get("_state") or {})


def _save_state(db: Session, p: Presentation, **fields) -> None:
    _touch(db, p, options={**(p.options or {}), "_state": {**_state(p), **fields}})


def _saved_outline(p) -> PresentationOutlineResponse | None:
    raw = _state(p).get("outline")
    if not raw:
        return None
    try:
        return PresentationOutlineResponse.model_validate(raw)
    except ValidationError:
        log.warning("Presentation %s: the stored outline is unreadable, so it is written again", p.id)
        return None


def _saved_deck(p) -> PresentationContent | None:
    """The deck written by an earlier run of this row. Only used when that run got past the slide-writing step."""
    if _state(p).get("phase") not in ("slides", "images") or not p.deck:
        return None
    try:
        return PresentationContent.model_validate(p.deck)
    except ValidationError:
        log.warning("Presentation %s: the stored deck is unreadable, so the slides are written again", p.id)
        return None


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




def _outline(db, p, generator, sources):
    saved = _saved_outline(p)
    if saved is not None:  # JOB-03: a resumed job does not ask the model for the outline again
        return saved
    _touch(db, p, stage="outline")
    outline = generator.outline(p.options, sources)
    _save_state(db, p, phase="outline", outline=outline.model_dump(mode="json"))  # OUT-07
    return outline


def _write_slides(db, p, generator, sources, outline):
    _touch(db, p, stage=f"content 0/{len(outline.slides)}")
    deck = generator.write_slides(
        p.options,
        sources,
        outline,
        progress=lambda stage: _touch(db, p, stage=stage),
    )
    # JOB-03: the written slides are saved now, so a crash during the pictures does not lose them.
    _touch(db, p, deck=deck.model_dump(mode="json"), options={**p.options, "_state": {**_state(p), "phase": "slides"}})
    return deck


def _images_wanted(p) -> bool:
    return (p.options or {}).get("image_mode", "none") == "generate"


def _add_images(db, p, generator, deck):
    """IMG-03 + IMG-05: write the picture prompts, free the text model, then draw the pictures one by one."""
    options = p.options or {}
    model = getattr(getattr(generator, "client", None), "model_name", None)
    topic = options.get("topic") or deck.presentation_title
    use_llm = options.get("image_prompt_llm", True)
    max_images = options.get("max_images", image_step.DEFAULT_MAX_IMAGES)

    _touch(db, p, stage="image prompts")
    image_step.plan_images(deck, topic, model=model, use_llm=use_llm, max_images=max_images)
    if use_llm:
        image_step.release_llm(model)  # Ollama gives its memory back before the image model is loaded

    pptx_path = artifacts.resolve(artifacts.presentation_file(p.notebook_id, p.id))
    images_dir = image_step.images_dir_for(pptx_path)
    _save_state(db, p, phase="images")

    def save_progress(done: int, total: int) -> None:  # JOB-03: after every picture the deck (with its asset ids) is saved
        _touch(db, p, stage=f"images {done}/{total}", deck=deck.model_dump(mode="json"))

    with image_step.deck_job(p.id):  # JOB-08
        failures = image_step.generate_images(
            deck, images_dir, image_generation.get_image_generator(), p.id, on_image=save_progress
        )
    deck.warnings.extend(failures)
    return deck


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
    """Execute the stages using a dedicated worker-owned database session."""
    db = database.SessionLocal()
    try:
        prepared = _prepare(db, presentation_id)
        if prepared is None:
            return

        p, documents, generator = prepared
        deck = _saved_deck(p)  # JOB-03: skip the text steps when an earlier run already finished them
        if deck is None:
            sources = _read_context(db, p, generator, documents)
            outline = _outline(db, p, generator, sources)
            deck = _write_slides(db, p, generator, sources, outline)
        if _images_wanted(p):
            deck = _add_images(db, p, generator, deck)
        relative = _render(db, p, deck)
        _finish(db, p, relative)
    except Exception as exc:
        log.exception("Presentation %s failed", presentation_id)
        _fail(db, presentation_id, exc)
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


def requeue_interrupted_jobs() -> list[int]:
    """JOB-03 (optional): put interrupted jobs that already saved progress back to PENDING and return their ids.

    The caller (server start-up) then starts run_generation for each id. Jobs with no saved progress are failed
    exactly like fail_interrupted_jobs() does."""
    db = database.SessionLocal()
    try:
        requeued: list[int] = []
        stuck = (
            db.query(Presentation)
            .filter(Presentation.status.in_([PresentationStatus.PENDING, PresentationStatus.RUNNING]))
            .all()
        )
        for p in stuck:
            if _state(p).get("phase"):
                _touch(db, p, status=PresentationStatus.PENDING, stage="resuming")
                requeued.append(p.id)
            else:
                _touch(db, p, status=PresentationStatus.FAILED, error="Interrupted by a server restart.")
        return requeued
    finally:
        db.close()
