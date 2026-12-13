"""Per-slide controls of a presentation (JOB-06 / IMG-11): regenerate a slide, redraw or remove its picture, serve pictures.

Put this file next to the presentations router (backend/app/api/) and register it where that router is included:

    from app.api import presentation_slides
    app.include_router(presentation_slides.router)

Every route needs a logged-in user and an owned presentation (404 for other people's), like the main router.

Long operations (a slide written again, a picture drawn) answer 202 at once and run in the background; the client polls
GET /presentations/{id}/activity until `busy` is null, then reads the deck again. Removing a picture only draws the
deck again, so it answers when it is done. A presentation takes ONE operation at a time (app/presentations/guard.py):
anything else answers 409, and so does a stale `updated_at` when the client sends one.
"""

import logging
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.api.deps import get_current_user, get_owned_presentation
from app.artifacts import manager as artifacts
from app.database.models import Presentation
from app.presentations import generator as deck_generation
from app.presentations import guard
from app.presentations.pptx.images import FolderResolver
from app.presentations.rendering import image_folder
from app.presentations.runner import (
    SlideRegenerationError,
    regenerate_slide,
    regenerate_slide_image,
    remove_slide_image,
)

log = logging.getLogger(__name__)

router = APIRouter(tags=["Presentation slides"], dependencies=[Depends(get_current_user)])


class SlideRequest(BaseModel):
    """Optional body of the regenerate routes."""

    expected_updated_at: datetime | None = Field(
        None, description="The updated_at the client last read; a different current value answers 409"
    )


class ImageRequest(SlideRequest):
    prompt: str | None = Field(
        None,
        max_length=400,
        description="A short English description of the picture. Empty = draw the slide's own prompt again",
    )


class ActivityOut(BaseModel):
    status: str
    busy: str | None = Field(None, description="The operation running now (generation, regenerate slide 3 ...) or null")
    last_result: dict | None = Field(None, description="How the last background operation ended: ok and error")


def _conflict(exc: Exception) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, str(exc))


def _check_free(presentation: Presentation) -> None:
    """Refuse at once (409) when something is running; the background job checks again when it starts."""
    running = guard.active_operation(presentation.id)
    if running is not None:
        raise _conflict(guard.PresentationBusy(f"Presentation {presentation.id} is busy: {running} is running."))
    try:
        guard.ensure_finished(presentation)
    except guard.PresentationBusy as exc:
        raise _conflict(exc) from exc


def _in_background(presentation_id: int, operation: str, work, **kwargs) -> None:
    """Run `work` and remember how it ended (the client reads it from /activity)."""
    try:
        work(presentation_id, **kwargs)
    except Exception as exc:  # the client learns about it from /activity; the log keeps the details
        log.exception("%s failed for presentation %s", operation, presentation_id)
        message = str(exc) if isinstance(exc, (SlideRegenerationError, guard.PresentationBusy, guard.PresentationConflict)) \
            else deck_generation.generation_error_message(exc)
        guard.record_outcome(presentation_id, operation, message[:500])
    else:
        guard.record_outcome(presentation_id, operation, None)


@router.get(
    "/presentations/{presentation_id}/activity",
    response_model=ActivityOut,
    summary="Is something running on this presentation, and how did the last operation end",
)
def activity(presentation: Presentation = Depends(get_owned_presentation)):
    return ActivityOut(
        status=presentation.status,
        busy=guard.active_operation(presentation.id),
        last_result=guard.last_outcome(presentation.id),
    )


@router.post(
    "/presentations/{presentation_id}/slides/{slide_number}/regenerate",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Write one slide again from the saved outline and sources (its picture is drawn again too)",
)
def regenerate(
    slide_number: int,
    background: BackgroundTasks,
    body: SlideRequest | None = None,
    presentation: Presentation = Depends(get_owned_presentation),
):
    _check_free(presentation)
    background.add_task(
        _in_background,
        presentation.id,
        f"regenerate slide {slide_number}",
        regenerate_slide,
        slide_number=slide_number,
        expected_updated_at=body.expected_updated_at if body else None,
    )
    return {"accepted": True}


@router.post(
    "/presentations/{presentation_id}/slides/{slide_number}/image/regenerate",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Draw a new picture for one slide (optionally from a new prompt)",
)
def regenerate_image(
    slide_number: int,
    background: BackgroundTasks,
    body: ImageRequest | None = None,
    presentation: Presentation = Depends(get_owned_presentation),
):
    _check_free(presentation)
    background.add_task(
        _in_background,
        presentation.id,
        f"regenerate image {slide_number}",
        regenerate_slide_image,
        slide_number=slide_number,
        prompt=body.prompt if body else None,
        expected_updated_at=body.expected_updated_at if body else None,
    )
    return {"accepted": True}


@router.delete(
    "/presentations/{presentation_id}/slides/{slide_number}/image",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Take the picture off a slide and draw the deck again",
)
def delete_image(
    slide_number: int,
    expected_updated_at: datetime | None = None,
    presentation: Presentation = Depends(get_owned_presentation),
):
    try:
        remove_slide_image(presentation.id, slide_number, expected_updated_at=expected_updated_at)
    except (guard.PresentationBusy, guard.PresentationConflict) as exc:
        raise _conflict(exc) from exc
    except SlideRegenerationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/presentations/{presentation_id}/images/{asset_id}",
    summary="A generated picture of the deck (the asset_id comes from the slide's image)",
)
def get_image(asset_id: str, presentation: Presentation = Depends(get_owned_presentation)):
    path = FolderResolver(artifacts.resolve(image_folder(presentation)))(asset_id)  # None for anything outside the folder
    if path is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such picture.")
    return FileResponse(path, media_type="image/png")
