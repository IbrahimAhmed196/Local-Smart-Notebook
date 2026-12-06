"""FastAPI endpoints for infographic validation, generation, and rendering."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, ValidationError, computed_field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_owned_notebook
from app.database.database import get_db
from app.database.models import Infographic, Notebook, User
from app.infographic.pipeline import generate_infographic_plan
from app.infographic.rendering import (
    RenderingError,
    render_infographic,
)
from app.infographic.schema import InfographicPlan


router = APIRouter(
    prefix="/api/infographic",
    tags=["Infographic"],
)


@router.post("/validate")
def validate_infographic(plan: InfographicPlan):
    """Validate the submitted plan's schema and return normalized JSON."""
    return {
        "success": True,
        "message": "Infographic schema validation passed.",
        "data": plan.model_dump(mode="json"),
    }


async def _read_text_report(file: UploadFile) -> str:
    """Read a UTF-8 .txt upload and return its non-empty text."""
    if not file.filename:
        raise HTTPException(
            status_code=400,
            detail="No filename was provided.",
        )

    if not file.filename.lower().endswith(".txt"):
        raise HTTPException(
            status_code=415,
            detail="Currently, only .txt reports are supported.",
        )

    content = await file.read()

    if not content:
        raise HTTPException(
            status_code=400,
            detail="The uploaded file is empty.",
        )

    try:
        report = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=400,
            detail="The report must be a valid UTF-8 text file.",
        ) from exc

    if not report.strip():
        raise HTTPException(
            status_code=400,
            detail="The report contains no readable text.",
        )

    return report


async def _extract_report_text(
    file: UploadFile | None = None,
    report: str | None = None,
) -> str:
    if file is not None and file.filename is not None:
        return await _read_text_report(file)
    if report is not None:
        if not report.strip():
            raise HTTPException(
                status_code=400,
                detail="The report contains no readable text.",
            )
        return report.strip()
    if file is not None:
        return await _read_text_report(file)
    raise HTTPException(
        status_code=400,
        detail="No filename was provided.",
    )


async def _render_response(
    plan: InfographicPlan,
    output_format: str,
    scale: float,
) -> Response:
    """Render a validated plan and return the artifact to the client."""
    result = await render_infographic(
        plan,
        output_format=output_format,
        scale=scale,
    )

    return Response(
        content=result.content,
        media_type=result.media_type,
        headers={
            "Content-Disposition": (
                f'inline; filename="infographic.{result.extension}"'
            )
        },
    )


@router.post("/generate")
async def generate_infographic(
    file: UploadFile | None = File(None),
    report: str | None = Form(None),
):
    """Analyze a report and return a validated infographic plan."""
    try:
        report_text = await _extract_report_text(file, report)
        plan = generate_infographic_plan(report_text)

        return {
            "success": True,
            "message": (
                "Infographic plan generated and verified successfully."
            ),
            "data": plan.model_dump(mode="json"),
        }

    except HTTPException:
        raise

    except ValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "error": "Schema validation failed.",
                "details": exc.errors(include_url=False),
            },
        ) from exc

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "error": "Infographic validation failed.",
                "details": str(exc),
            },
        ) from exc

    except RuntimeError as exc:
        raise HTTPException(
            status_code=502,
            detail={
                "error": "Infographic generation failed.",
                "details": str(exc),
            },
        ) from exc

    finally:
        if file is not None:
            await file.close()


@router.post("/render")
async def render_existing_plan(
    plan: InfographicPlan,
    output_format: Literal["png", "html"] = Query(
        "png",
        alias="format",
    ),
    scale: float = Query(2.0, ge=1.0, le=3.0),
):
    """Render an existing validated infographic plan."""
    try:
        return await _render_response(
            plan,
            output_format,
            scale,
        )

    except HTTPException:
        raise

    except ValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "error": "Schema validation failed.",
                "details": exc.errors(include_url=False),
            },
        ) from exc

    except RenderingError as exc:
        raise HTTPException(
            status_code=502,
            detail={
                "error": "Infographic rendering failed.",
                "details": str(exc),
            },
        ) from exc

    except RuntimeError as exc:
        raise HTTPException(
            status_code=502,
            detail={
                "error": "Infographic rendering failed.",
                "details": str(exc),
            },
        ) from exc

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "error": "Invalid rendering request.",
                "details": str(exc),
            },
        ) from exc


@router.post("/generate-image")
async def generate_and_render_infographic(
    file: UploadFile | None = File(None),
    report: str | None = Form(None),
    output_format: Literal["png", "html"] = Query(
        "png",
        alias="format",
    ),
    scale: float = Query(2.0, ge=1.0, le=3.0),
):
    """Upload report -> analyze -> validate -> render."""
    try:
        report_text = await _extract_report_text(file, report)
        plan = generate_infographic_plan(report_text)

        return await _render_response(
            plan,
            output_format,
            scale,
        )

    except HTTPException:
        raise

    except ValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "error": "Schema validation failed.",
                "details": exc.errors(include_url=False),
            },
        ) from exc

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "error": "Infographic validation failed.",
                "details": str(exc),
            },
        ) from exc

    except RenderingError as exc:
        raise HTTPException(
            status_code=502,
            detail={
                "error": "Infographic generation or rendering failed.",
                "details": str(exc),
            },
        ) from exc

    except RuntimeError as exc:
        raise HTTPException(
            status_code=502,
            detail={
                "error": "Infographic generation or rendering failed.",
                "details": str(exc),
            },
        ) from exc

    finally:
        if file is not None:
            await file.close()


# ---- Database-backed Notebook Infographics -------------------------------------------

class InfographicOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    notebook_id: int
    conversation_id: int | None = None
    document_id: int | None = None
    source_filename: str | None = None
    title: str
    prompt: str | None = None
    mime_type: str = "image/png"
    file_path: str | None = None
    created_at: datetime | None = None

    @computed_field
    @property
    def image_url(self) -> str:
        if self.file_path:
            return f"/artifacts/{self.file_path}"
        return f"/api/infographic/saved/{self.id}/image"


class InfographicDetailOut(InfographicOut):
    plan: dict


def _get_owned_infographic(infographic_id: int, db: Session, user: User) -> Infographic:
    row = db.get(Infographic, infographic_id)
    if row is None or row.notebook.user_id != user.id:
        raise HTTPException(status_code=404, detail="Infographic not found.")
    return row


@router.get(
    "/notebooks/{notebook_id}",
    response_model=list[InfographicOut],
    summary="List saved infographics of a notebook (or a single chat) from the database",
)
def list_notebook_infographics(
    conversation_id: int | None = Query(None, description="Filter strictly to infographics created in this chat"),
    notebook: Notebook = Depends(get_owned_notebook),
    db: Session = Depends(get_db),
):
    stmt = select(Infographic).where(Infographic.notebook_id == notebook.id)
    if conversation_id is not None:
        stmt = stmt.where(Infographic.conversation_id == conversation_id)
    stmt = stmt.order_by(Infographic.created_at.desc(), Infographic.id.desc())
    return list(db.scalars(stmt))


@router.get(
    "/saved/{infographic_id}",
    response_model=InfographicDetailOut,
    summary="Get saved infographic metadata and JSON plan",
)
def get_saved_infographic(
    infographic_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return _get_owned_infographic(infographic_id, db, current_user)


@router.get(
    "/saved/{infographic_id}/image",
    summary="Download saved infographic image bytes directly from SQLite",
)
def get_saved_infographic_image(
    infographic_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    row = _get_owned_infographic(infographic_id, db, current_user)
    return Response(
        content=row.image_data,
        media_type=row.mime_type or "image/png",
        headers={
            "Content-Disposition": f'inline; filename="infographic_{row.id}.png"',
        },
    )


@router.delete(
    "/saved/{infographic_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a saved infographic from the database",
)
def delete_saved_infographic(
    infographic_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    row = _get_owned_infographic(infographic_id, db, current_user)
    db.delete(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
