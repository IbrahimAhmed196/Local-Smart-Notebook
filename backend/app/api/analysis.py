import base64
from io import BytesIO
from pathlib import Path
from typing import Any, BinaryIO
from uuid import uuid4

import pandas as pd
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.analysis import codegen
from app.analysis.table import read_table
from app.api.deps import get_current_user, get_owned_document
from app.artifacts import manager as artifact_manager
from app.database.database import get_db
from app.database.models import Conversation, Document, User
from app.llm.errors import LlmUnavailableError
from app.llm.ollama_client import LlmChatError, OllamaChatClient, OllamaJSONClient
from app.sandbox import executor
from app.schemas.chat import MessageResponse
from app.services import chat_service, document_service

router = APIRouter(prefix="/analysis", tags=["analysis"])
MAX_CODE_RETRIES = 2
MAX_UPLOAD_BYTES = 50 * 1024 * 1024
ALLOWED_EXTS = {".csv", ".txt", ".xlsx", ".xlsm", ".xls"}
EXCEL_EXTS = {".xlsx", ".xlsm", ".xls"}
MAX_MARKDOWN_ROWS = 50


class DocumentAnalyzeRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=10000)
    sheet: str | None = None
    conversation_id: int | None = None
    show_prompt: bool = False


def _read_upload(file: UploadFile, sheet: str | None) -> pd.DataFrame:
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXTS:
        raise HTTPException(400, f"Unsupported file type '{ext}'")
    if file.size is not None and file.size > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File larger than 50 MB")
    try:
        return read_table(file.file, ext, sheet)
    except Exception as exc:
        raise HTTPException(400, f"Could not read file: {exc}") from exc


def _cell_str(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        text = f"{value:,.4f}".rstrip("0").rstrip(".") if abs(value) >= 0.0001 or value == 0 else f"{value:.4g}"
    else:
        text = str(value)
    return text.replace("\r", " ").replace("\n", " ").replace("|", "\\|").strip()


def _build_markdown_table(headers: list[str], rows: list[list[Any]]) -> str:
    if not headers:
        return "_Empty table_"
    shown = rows[:MAX_MARKDOWN_ROWS]
    head_line = "| " + " | ".join(_cell_str(h) for h in headers) + " |"
    sep_line = "| " + " | ".join("---" for _ in headers) + " |"
    body_lines = [
        "| " + " | ".join(_cell_str(v) for v in row) + " |"
        for row in shown
    ]
    out = "\n".join([head_line, sep_line, *body_lines])
    if len(rows) > MAX_MARKDOWN_ROWS:
        out += f"\n\n*(Showing first {MAX_MARKDOWN_ROWS} of {len(rows)} rows)*"
    return out


def format_analysis_markdown(
    filename: str,
    rows: int,
    columns: list[str],
    result_type: str,
    result: Any,
    code: str,
    sheet: str | None = None,
) -> str:
    sheet_part = f" · Sheet **{sheet}**" if sheet else ""
    parts = [
        f"Analysis of **{filename}**{sheet_part} ({rows:,} rows × {len(columns)} columns):"
    ]

    if result_type == "scalar":
        parts.append(f"**Result:** `{_cell_str(result)}`")
    elif result_type == "series" and isinstance(result, dict):
        idx = result.get("index") or []
        data = result.get("data") or []
        val_name = str(result.get("name") or "Value")
        table_rows = [[i, v] for i, v in zip(idx, data)]
        parts.append(_build_markdown_table(["Index", val_name], table_rows) if table_rows else "_Empty series_")
    elif result_type == "table" and isinstance(result, dict):
        cols = [str(c) for c in (result.get("columns") or [])]
        idx = result.get("index") or []
        data = result.get("data") or []
        default_idx = idx == list(range(len(data)))
        if default_idx:
            headers = cols
            table_rows = [list(r) for r in data]
        else:
            headers = ["Index", *cols]
            table_rows = [[i, *list(r)] for i, r in zip(idx, data)]
        parts.append(_build_markdown_table(headers, table_rows) if table_rows else "_Empty result table_")
    elif result is not None:
        parts.append(f"**Result:** `{_cell_str(result)}`")

    if code and code.strip():
        parts.append(f"```python\n{code.strip()}\n```")

    return "\n\n".join(parts)


def _execute_analysis(
    stream: BinaryIO,
    df: pd.DataFrame,
    ext: str,
    question: str,
    sheet: str | None,
    show_prompt: bool,
) -> dict | JSONResponse:
    prompt = codegen.build_user_prompt(codegen.build_schema(df), question)
    client = OllamaChatClient(model_name="qwen2.5-coder:7b")
    generation_prompt = prompt
    for attempt in range(MAX_CODE_RETRIES + 1):
        try:
            code = codegen.generate_from_prompt(client, generation_prompt)
        except LlmChatError as exc:
            raise HTTPException(503, str(exc)) from exc

        error = codegen.check_syntax(code)
        if error is None:
            try:
                result = executor.execute(stream, ext, sheet, code)
                break
            except executor.SandboxError as exc:
                if exc.status != 422:
                    return JSONResponse(status_code=exc.status, content={"detail": str(exc), "code": code})
                error = str(exc)

        if attempt == MAX_CODE_RETRIES:
            return JSONResponse(status_code=422, content={"detail": error, "code": code})
        generation_prompt = codegen.repair_prompt(prompt, code, error)

    response = {
        "model": client.model_name,
        "rows": len(df),
        "columns": list(map(str, df.columns)),
        "code": code,
        "syntax_error": None,
        **result,
    }
    if show_prompt:
        response["prompt"] = prompt
    return response


@router.post("/schema")
def schema(file: UploadFile = File(...), sheet: str | None = Form(None)):
    df = _read_upload(file, sheet)
    return {"filename": file.filename, "schema": codegen.build_schema(df)}


@router.post("/analyze")
def analyze(
    file: UploadFile = File(...),
    question: str = Form(...),
    sheet: str | None = Form(None),
    show_prompt: bool = Form(False),
):
    """Generate pandas code and return it with the result from Docker."""
    if not question.strip():
        raise HTTPException(400, "question is empty")
    df = _read_upload(file, sheet)
    ext = Path(file.filename or "").suffix.lower()
    return _execute_analysis(file.file, df, ext, question, sheet, show_prompt)


@router.get("/documents/{document_id}/schema")
def document_schema(
    sheet: str | None = Query(default=None),
    conversation_id: int | None = Query(default=None),
    document: Document = Depends(get_owned_document),
):
    """Inspect columns, row count, Excel worksheet names, and compact schema of an uploaded spreadsheet."""
    if conversation_id is not None and document.conversation_id != conversation_id:
        raise HTTPException(404, "Document not found in this chat")

    raw_bytes = document_service.get_file_bytes(document)
    ext = f".{document.file_type.lower().lstrip('.')}"
    if ext not in ALLOWED_EXTS:
        raise HTTPException(400, f"Unsupported file type '{ext}' for Data Analysis")

    sheets: list[str] = []
    active_sheet = sheet or None
    try:
        if ext in EXCEL_EXTS:
            with pd.ExcelFile(BytesIO(raw_bytes)) as workbook:
                sheets = [str(s) for s in workbook.sheet_names]
            if active_sheet and active_sheet not in sheets:
                raise HTTPException(400, f"Worksheet '{active_sheet}' not found in '{document.filename}'")
            if not active_sheet and sheets:
                active_sheet = sheets[0]

        df = read_table(BytesIO(raw_bytes), ext, active_sheet)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(400, f"Could not read spreadsheet: {exc}") from exc

    return {
        "document_id": document.id,
        "filename": document.filename,
        "rows": len(df),
        "columns": list(map(str, df.columns)),
        "sheets": sheets,
        "active_sheet": active_sheet,
        "schema": codegen.build_schema(df),
    }


@router.post("/documents/{document_id}/analyze")
def analyze_document(
    req: DocumentAnalyzeRequest,
    document: Document = Depends(get_owned_document),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Run Docker-sandboxed pandas analysis on an uploaded spreadsheet and optionally persist messages + chart."""
    question = req.question.strip()
    if not question:
        raise HTTPException(400, "question is empty")

    conversation: Conversation | None = None
    if req.conversation_id is not None:
        conversation = db.get(Conversation, req.conversation_id)
        if (
            conversation is None
            or conversation.notebook.user_id != current_user.id
            or conversation.notebook_id != document.notebook_id
            or document.conversation_id != conversation.id
        ):
            raise HTTPException(404, "Document not found in this chat")

    raw_bytes = document_service.get_file_bytes(document)
    ext = f".{document.file_type.lower().lstrip('.')}"
    if ext not in ALLOWED_EXTS:
        raise HTTPException(400, f"Unsupported file type '{ext}' for Data Analysis")

    active_sheet = (req.sheet or "").strip() or None
    try:
        if ext in EXCEL_EXTS and active_sheet is None:
            with pd.ExcelFile(BytesIO(raw_bytes)) as workbook:
                names = [str(s) for s in workbook.sheet_names]
                active_sheet = names[0] if names else None
        df = read_table(BytesIO(raw_bytes), ext, active_sheet)
    except Exception as exc:
        raise HTTPException(400, f"Could not read spreadsheet: {exc}") from exc

    outcome = _execute_analysis(BytesIO(raw_bytes), df, ext, question, active_sheet, req.show_prompt)

    if isinstance(outcome, JSONResponse):
        return outcome

    rel_plot_path: str | None = None
    image_url: str | None = None
    plot_b64 = outcome.get("plot_png_base64")
    if plot_b64:
        png_bytes = base64.b64decode(plot_b64)
        rel_plot_path = f"notebook_{document.notebook_id}/analysis/plot_{uuid4().hex[:12]}.png"
        abs_plot = artifact_manager.resolve(rel_plot_path)
        abs_plot.parent.mkdir(parents=True, exist_ok=True)
        abs_plot.write_bytes(png_bytes)
        image_url = f"/artifacts/{rel_plot_path}"

    report_md = format_analysis_markdown(
        filename=document.filename,
        rows=outcome["rows"],
        columns=outcome["columns"],
        result_type=outcome["result_type"],
        result=outcome["result"],
        code=outcome["code"],
        sheet=active_sheet,
    )

    response = {
        **outcome,
        "document_id": document.id,
        "filename": document.filename,
        "sheet": active_sheet,
        "report_markdown": report_md,
        "image_url": image_url,
    }

    if conversation is not None:
        user_msg = chat_service.add_message(
            db, conversation, question, sender="user", feature="analysis"
        )
        assistant_msg = chat_service.add_message(
            db,
            conversation,
            report_md,
            sender="assistant",
            feature="analysis",
            artifact_path=rel_plot_path,
            artifact_type="image/png" if rel_plot_path else None,
        )
        response["user_message"] = MessageResponse.model_validate(user_msg).model_dump(mode="json")
        response["assistant_message"] = MessageResponse.model_validate(assistant_msg).model_dump(mode="json")

    return response
