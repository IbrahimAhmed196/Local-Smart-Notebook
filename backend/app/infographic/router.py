
"""FastAPI endpoints for infographic validation, generation, and rendering."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, ValidationError, computed_field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_owned_notebook
from app.core.config import settings
from app.core.security import decode_access_token
from app.database.database import SessionLocal, get_db
from app.database.models import Conversation, Document, Infographic, Notebook, User
from app.infographic.ingestion import (
    MissingDependencyError,
    UnsupportedFileTypeError,
    extract_text_from_bytes,
)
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
    """Read any supported upload (TXT, MD, PDF, DOCX, CSV, XLSX, PPTX, HTML, JSON, image) and return text."""
    if not file.filename:
        raise HTTPException(
            status_code=400,
            detail="No filename was provided.",
        )

    content = await file.read()

    if not content:
        raise HTTPException(
            status_code=400,
            detail="The uploaded file is empty.",
        )

    try:
        return extract_text_from_bytes(content, file.filename)
    except UnsupportedFileTypeError as exc:
        raise HTTPException(
            status_code=415,
            detail=str(exc),
        ) from exc
    except MissingDependencyError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc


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
    interactive: bool | None = None,
    compact: bool = False,
    width: int | None = None,
    layout: str | None = None,
) -> Response:
    """Render a validated plan and return the artifact to the client."""
    result = await render_infographic(
        plan,
        output_format=output_format,
        scale=scale,
        interactive=interactive,
        compact=compact,
        width=width,
        layout=layout,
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
    scale: float = Query(1.25, ge=0.5, le=3.0),
    layout: Literal["auto", "summary", "statistics", "comparison", "process", "timeline"] = Query("auto", description="auto = use the plan type. \"summary\" renders a one-page summary poster for ANY plan; the others force that layout."),
    compact: bool = Query(False, description="Shorter, narrower layout: tighter spacing, no hero art/KPI strip/chapter blurbs, at most 2 takeaways."),
    width: int | None = Query(None, ge=480, le=2400, description="Canvas width in CSS px. Overrides the layout default (compact default is about 900)."),
    interactive: bool = Query(True, description="HTML only: add animation, tooltips, spotlight, sorting and evidence panels. PNG is always static."),
):
    """Render an existing validated infographic plan."""
    try:
        return await _render_response(
            plan,
            output_format,
            scale,
            interactive,
            compact,
            width,
            layout,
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


def _read_stored_document_text(doc: Document) -> str:
    """Extract readable text from a chat Document (supports disk files and DB-stored spreadsheets)."""
    from app.services import document_context, file_storage

    raw_bytes: bytes | None = None
    if doc.file_data:
        raw_bytes = bytes(doc.file_data)
    elif doc.file_path and not doc.file_path.startswith("db://"):
        disk_path = file_storage.resolve(doc.file_path)
        if disk_path.is_file():
            raw_bytes = disk_path.read_bytes()

    if raw_bytes:
        try:
            return extract_text_from_bytes(raw_bytes, doc.filename)
        except Exception:
            pass

    pages = document_context.read_document(doc)
    return "\n\n".join(txt.strip() for _, txt in pages if txt and txt.strip())


def _trim_doc_text_for_prompt(filename: str, full_text: str, query: str, budget_chars: int = 24000) -> str:
    """Keep full text when moderate in size; select relevant chunks when large so 60k limit is respected."""
    if len(full_text) <= budget_chars:
        return full_text
    from app.services import document_context

    chunks = [
        document_context.Chunk(filename, None, piece)
        for piece in document_context._split(full_text)
    ]
    picked = document_context.pick_chunks(chunks, query, budget_chars)
    return document_context.format_context(picked) or full_text[:budget_chars]


def _resolve_authenticated_conversation(
    db: Session, conversation_id: int, authorization: str | None
) -> tuple[User, Conversation]:
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required to generate an infographic inside a conversation.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user_id = decode_access_token(token.strip())
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    conversation = db.get(Conversation, conversation_id)
    if conversation is None or conversation.notebook.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    return user, conversation


@router.post("/generate-image")
async def generate_and_render_infographic(
    file: UploadFile | None = File(None),
    report: str | None = Form(None),
    output_format: Literal["png", "html"] = Query(
        "png",
        alias="format",
    ),
    scale: float = Query(1.25, ge=0.5, le=3.0),
    with_illustration: bool = Query(True, description="Generate a local SD-Turbo hero illustration and embed it in the infographic."),
    with_step_icons: bool = Query(True, description="Generate one local SD-Turbo icon for each infographic item."),
    layout: Literal["auto", "summary", "statistics", "comparison", "process", "timeline"] = Query("auto", description="auto = use the plan type. \"summary\" renders a one-page summary poster for ANY plan; the others force that layout."),
    compact: bool = Query(False, description="Shorter, narrower layout: tighter spacing, no hero art/KPI strip/chapter blurbs, at most 2 takeaways."),
    width: int | None = Query(None, ge=480, le=2400, description="Canvas width in CSS px. Overrides the layout default (compact default is about 900)."),
    interactive: bool = Query(True, description="HTML only: add animation, tooltips, spotlight, sorting and evidence panels. PNG is always static."),
    conversation_id: int | None = Query(None, description="Optional conversation ID to read chat documents and persist the generated infographic & messages."),
    document_id: int | None = Query(None, description="Optional chat document ID to build the infographic from."),
    authorization: str | None = Header(default=None, include_in_schema=False),
):
    """Upload report (or reference chat conversation/document) -> analyze -> validate -> optional local image -> render."""
    import asyncio
    import logging

    log = logging.getLogger(__name__)
    db: Session | None = SessionLocal() if conversation_id is not None else None
    try:
        conversation: Conversation | None = None
        source_doc: Document | None = None
        sources: list[str] = []
        prompt_text = (report or "").strip()

        if db is not None and conversation_id is not None:
            _, conversation = _resolve_authenticated_conversation(db, conversation_id, authorization)
            if file is not None and file.filename is not None:
                doc_text = await _read_text_report(file)
                sources = [file.filename]
                report_text = f"Instructions: {prompt_text}\n\n{doc_text}" if prompt_text else doc_text
            elif document_id is not None:
                source_doc = db.get(Document, document_id)
                if (
                    source_doc is None
                    or source_doc.notebook_id != conversation.notebook_id
                    or source_doc.conversation_id != conversation.id
                ):
                    raise HTTPException(status_code=404, detail="Document not found in this chat.")
                raw_doc_text = await asyncio.to_thread(_read_stored_document_text, source_doc)
                doc_text = _trim_doc_text_for_prompt(source_doc.filename, raw_doc_text, prompt_text or source_doc.filename)
                if not doc_text.strip():
                    raise HTTPException(status_code=400, detail=f"Document '{source_doc.filename}' contains no readable text.")
                sources = [source_doc.filename]
                report_text = f"Instructions: {prompt_text}\n\n{doc_text}" if prompt_text else doc_text
            else:
                chat_docs = list(
                    db.scalars(
                        select(Document)
                        .where(Document.conversation_id == conversation.id)
                        .order_by(Document.uploaded_at.asc(), Document.id.asc())
                    )
                )
                if chat_docs:
                    per_doc_budget = max(4000, 24000 // len(chat_docs))
                    parts: list[str] = []
                    for d in chat_docs:
                        raw_txt = await asyncio.to_thread(_read_stored_document_text, d)
                        trimmed = _trim_doc_text_for_prompt(d.filename, raw_txt, prompt_text or d.filename, per_doc_budget)
                        if trimmed.strip():
                            parts.append(f"[{d.filename}]\n{trimmed}")
                            sources.append(d.filename)
                    if parts:
                        joined = "\n\n".join(parts)
                        report_text = f"Instructions: {prompt_text}\n\n{joined}" if prompt_text else joined
                    elif prompt_text:
                        report_text = prompt_text
                    else:
                        raise HTTPException(status_code=400, detail="No readable text found in chat documents.")
                elif prompt_text:
                    report_text = prompt_text
                else:
                    raise HTTPException(status_code=400, detail="Enter a topic/report or upload a document first.")
        else:
            report_text = await _extract_report_text(file, report)

        plan = await asyncio.to_thread(generate_infographic_plan, report_text)
        if with_illustration or with_step_icons:
            try:
                from app.infographic.image_generation import generate_illustration, generate_step_icons
            except Exception as image_import_exc:
                log.warning("Local image generation is unavailable; using built-in theme visuals: %s", image_import_exc)
            else:
                # Artwork enhances the semantic, always-visible HTML visuals. If model weights or
                # optional dependencies are missing, retain the infographic rather than failing it.
                if with_illustration:
                    try:
                        plan.illustration_data_url = await asyncio.to_thread(
                            generate_illustration, plan.title, plan.subtitle, plan.summary, plan.theme
                        )
                    except Exception as image_exc:
                        log.warning("Hero artwork unavailable; using local theme visual: %s", image_exc)
                if with_step_icons:
                    try:
                        await asyncio.to_thread(generate_step_icons, plan, theme=plan.theme)
                    except Exception as image_exc:
                        log.warning("Step artwork unavailable; using local theme visuals: %s", image_exc)

        result = await render_infographic(
            plan,
            output_format=output_format,
            scale=scale,
            interactive=interactive,
            compact=compact,
            width=width,
            layout=layout,
        )

        extra_headers: dict[str, str] = {}
        if db is not None and conversation is not None:
            from app.artifacts import manager
            from app.services import chat_service

            user_content = prompt_text or (f"Generate infographic from {sources[0]}" if sources else plan.title)
            user_message = chat_service.add_message(
                db, conversation, user_content, chat_service.USER_SENDER, feature="infographic"
            )

            filename = f"infographic_{user_message.id}.{result.extension}"
            rel_path = f"notebook_{conversation.notebook_id}/infographics/{filename}"
            abs_path = manager.resolve(rel_path)
            abs_path.parent.mkdir(parents=True, exist_ok=True)
            abs_path.write_bytes(result.content)

            src_name = source_doc.filename if source_doc else (sources[0] if sources else None)
            infographic_row = Infographic(
                notebook_id=conversation.notebook_id,
                conversation_id=conversation.id,
                document_id=source_doc.id if source_doc else None,
                source_filename=src_name,
                title=(getattr(plan, "title", None) or user_content[:120]).strip(),
                prompt=user_content,
                plan=plan.model_dump(mode="json") if hasattr(plan, "model_dump") else {},
                image_data=result.content,
                mime_type=result.media_type or "image/png",
                file_path=rel_path,
            )
            db.add(infographic_row)
            db.commit()
            db.refresh(infographic_row)

            caption = (
                f'Infographic "{infographic_row.title}" generated from "{src_name}":'
                if src_name
                else f'Here is your generated infographic ("{infographic_row.title}"):'
            )
            assistant_message = chat_service.add_message(
                db,
                conversation,
                caption,
                chat_service.ASSISTANT_SENDER,
                feature="infographic",
                artifact_path=rel_path,
                artifact_type=result.media_type,
            )
            extra_headers = {
                "X-Infographic-Id": str(infographic_row.id),
                "X-User-Message-Id": str(user_message.id),
                "X-Assistant-Message-Id": str(assistant_message.id),
                "X-Artifact-Url": f"/artifacts/{rel_path}",
            }

        return Response(
            content=result.content,
            media_type=result.media_type,
            headers={
                "Content-Disposition": f'inline; filename="infographic.{result.extension}"',
                **extra_headers,
            },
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
        if db is not None:
            db.close()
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

