"""Presentation CRUD/use cases; generation jobs are submitted to the runner."""

import shutil
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.artifacts import manager as artifacts
from app.core.exceptions import ConflictError, InvalidFileError, NotFoundError
from app.database.models import Conversation, Notebook, Presentation, PresentationStatus
from app.jobs.manager import job_manager
from app.presentations import guard, runner
from app.presentations.rendering import image_folder, render_deck
from app.presentations.repository import selected_documents
from app.presentations.schemas.slide_content import PresentationContent
from app.schemas.presentations import PresentationCreate
from app.services import chat_service


def create_presentation(db: Session, notebook: Notebook, data: PresentationCreate) -> Presentation:
    selected_documents(db, notebook, data.document_ids)

    conversation: Conversation | None = None
    if data.conversation_id is not None:
        conversation = db.get(Conversation, data.conversation_id)
        if conversation is None or conversation.notebook_id != notebook.id:
            raise NotFoundError("Conversation not found in this notebook.")

    p = Presentation(
        notebook_id=notebook.id,
        title=data.title or data.topic[:150],
        status=PresentationStatus.PENDING,
        stage="queued",
        options=data.model_dump(),  # includes image_mode (IMG-11), which the runner reads
    )
    db.add(p)
    db.commit()
    db.refresh(p)

    if conversation is not None:
        user_msg = chat_service.add_message(
            db,
            conversation,
            data.topic,
            sender="user",
            feature="presentation",
        )
        assistant_msg = chat_service.add_message(
            db,
            conversation,
            f'Generating presentation "{p.title}"…',
            sender="assistant",
            feature="presentation",
            artifact_path=f"presentation:{p.id}",
            artifact_type="presentation",
        )
        p.options = {
            **(p.options or {}),
            "conversation_id": conversation.id,
            "user_message_id": user_msg.id,
            "assistant_message_id": assistant_msg.id,
        }
        db.commit()
        db.refresh(p)

    job_manager.submit(runner.run_generation, p.id)
    db.refresh(p)
    return p


def update_deck(
    db: Session, p: Presentation, deck: PresentationContent, expected_updated_at: datetime | None = None
) -> Presentation:
    """Render a manually edited deck without calling the model.

    JOB-08: the presentation is held while it is drawn, so it is refused (409) while it is being generated, cancelled,
    regenerated or edited by someone else, and, when the client sends the `updated_at` it last read, when the
    presentation has changed since."""
    try:
        with guard.edit_guard(db, p.id, "edit deck", expected_updated_at=expected_updated_at) as row:
            try:
                relative = render_deck(row, deck)
            except Exception as exc:
                raise InvalidFileError(f"The deck could not be drawn: {exc}")

            row.deck = deck.model_dump(mode="json")
            row.file_path = relative
            row.status = PresentationStatus.COMPLETED
            row.stage = "done"
            row.error = None
            row.updated_at = datetime.utcnow()
            db.commit()
            db.refresh(row)
            return row
    except (guard.PresentationBusy, guard.PresentationConflict) as exc:
        raise ConflictError(str(exc)) from exc


def get_deck(p: Presentation) -> PresentationContent:
    if not p.deck:
        raise ConflictError("The presentation has no slides yet.")
    return PresentationContent.model_validate(p.deck)


def get_download(p: Presentation) -> Path:
    if p.status != PresentationStatus.COMPLETED or not p.file_path:
        raise ConflictError("The presentation is not ready yet.")
    path = artifacts.resolve(p.file_path)
    if not path.is_file():
        raise NotFoundError("The presentation file is missing on the server.")
    return path


def list_presentations(
    db: Session,
    notebook: Notebook,
    conversation_id: int | None = None,
) -> list[Presentation]:
    rows = (
        db.query(Presentation)
        .filter(Presentation.notebook_id == notebook.id)
        .order_by(Presentation.id.desc())
        .all()
    )
    if conversation_id is None:
        return rows
    return [
        p
        for p in rows
        if (p.options or {}).get("conversation_id") == conversation_id
    ]


def delete_presentation(db: Session, p: Presentation) -> None:
    running = guard.active_operation(p.id)
    if running is not None and running != "generation":  # a slide or picture is being redrawn right now
        raise ConflictError(f"The presentation is busy: {running} is running.")
    if p.file_path:
        artifacts.delete(p.file_path)
    shutil.rmtree(artifacts.resolve(image_folder(p)), ignore_errors=True)  # IMG-05: its generated pictures
    db.delete(p)
    db.commit()
