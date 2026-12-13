from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_owned_notebook, get_owned_presentation
from app.database.database import get_db
from app.database.models import Notebook, Presentation
from app.presentations import image_service
from app.presentations.image_step import BusyError
from app.presentations.repository import InvalidPresentationDocuments
from app.presentations.schemas.slide_content import PresentationContent
from app.schemas.presentations import (
    PresentationCreate,
    PresentationOptionsOut,
    PresentationOut,
    SlideImageControls,
)
from app.services import presentation_service as service

PPTX_TYPE = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
VERSION_HEADER = "X-Deck-Version"

# Every route needs a logged-in user. Ownership is checked by get_owned_notebook and
# get_owned_presentation (404 for other people's objects).
router = APIRouter(tags=["Presentations"], dependencies=[Depends(get_current_user)])


def _409_or_422(call):
    """Busy or stale -> 409 Conflict. A request that cannot work (no such slide, wrong layout) -> 422."""
    try:
        return call()
    except BusyError as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get(
    "/presentations/options",
    response_model=PresentationOptionsOut,
    summary="Available presentation capabilities and request limits",
)
def options():
    return PresentationOptionsOut.current()


@router.post(
    "/notebooks/{notebook_id}/presentations",
    response_model=PresentationOut,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start generating a presentation",
)
def create_presentation(
    data: PresentationCreate,
    notebook: Notebook = Depends(get_owned_notebook),
    db: Session = Depends(get_db),
):
    try:
        return service.create_presentation(db, notebook, data)
    except InvalidPresentationDocuments as exc:
        raise RequestValidationError([
            {"loc": ("body", "document_ids"), "msg": exc.detail, "type": "value_error"},
        ]) from exc


@router.get(
    "/notebooks/{notebook_id}/presentations",
    response_model=list[PresentationOut],
    summary="List the presentations of a notebook",
)
def list_presentations(
    conversation_id: int | None = Query(default=None),
    notebook: Notebook = Depends(get_owned_notebook),
    db: Session = Depends(get_db),
):
    return service.list_presentations(db, notebook, conversation_id=conversation_id)


@router.get(
    "/presentations/{presentation_id}",
    response_model=PresentationOut,
    summary="Status of a presentation (poll this while it is generating)",
)
def get_presentation(presentation: Presentation = Depends(get_owned_presentation)):
    return presentation


@router.get(
    "/presentations/{presentation_id}/deck",
    response_model=PresentationContent,
    summary="The slide JSON of a presentation (header X-Deck-Version = the version to send back when saving)",
)
def get_deck(response: Response, presentation: Presentation = Depends(get_owned_presentation)):
    deck = service.get_deck(presentation)
    response.headers[VERSION_HEADER] = str(image_service.deck_version(presentation))
    return deck


@router.put(
    "/presentations/{presentation_id}/deck",
    response_model=PresentationOut,
    summary="Replace the slide JSON and draw the file again (no AI call)",
)
def put_deck(
    deck: PresentationContent,
    response: Response,
    version: int | None = Query(default=None, description="X-Deck-Version you got from GET deck; a stale one gives 409"),
    presentation: Presentation = Depends(get_owned_presentation),
    db: Session = Depends(get_db),
):
    def save():
        image_service.ensure_idle(presentation)  # 409 while the job is still generating
        image_service.check_version(presentation, version)  # 409 when somebody else saved first
        saved = service.update_deck(db, presentation, deck)
        image_service.bump_version(db, presentation)
        return saved

    result = _409_or_422(save)
    response.headers[VERSION_HEADER] = str(image_service.deck_version(presentation))
    return result


@router.post(
    "/presentations/{presentation_id}/slides/{slide_number}/regenerate",
    response_model=PresentationOut,
    summary="Write ONE slide again from the saved outline (other slides do not change)",
)
def regenerate_slide(
    slide_number: int,
    presentation: Presentation = Depends(get_owned_presentation),
    db: Session = Depends(get_db),
):
    _409_or_422(lambda: image_service.regenerate_slide(db, presentation, slide_number))
    return presentation


@router.post(
    "/presentations/{presentation_id}/slides/{slide_number}/image/regenerate",
    response_model=PresentationOut,
    summary="Make a new picture for one slide, or switch it off / on, or use your own prompt",
)
def regenerate_slide_image(
    slide_number: int,
    controls: SlideImageControls | None = None,
    presentation: Presentation = Depends(get_owned_presentation),
    db: Session = Depends(get_db),
):
    controls = controls or SlideImageControls()
    _409_or_422(
        lambda: image_service.regenerate_slide_image(
            db,
            presentation,
            slide_number,
            new_variation=controls.new_variation,
            prompt=controls.prompt,
            enabled=controls.enabled,
            placement=controls.placement,
        )
    )
    return presentation


@router.get("/presentations/{presentation_id}/download", summary="Download the .pptx file")
def download(presentation: Presentation = Depends(get_owned_presentation)):
    path = service.get_download(presentation)
    return FileResponse(path, media_type=PPTX_TYPE, filename=f"{presentation.title[:80]}.pptx")


@router.delete(
    "/presentations/{presentation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a presentation and its file",
)
def delete_presentation(
    presentation: Presentation = Depends(get_owned_presentation),
    db: Session = Depends(get_db),
):
    service.delete_presentation(db, presentation)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
