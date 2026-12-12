"""Multi-format document ingestion for the infographic pipeline.

Converts uploaded files (TXT, MD, JSON, PDF, DOCX, CSV, XLSX, PPTX, HTML, and images)
into clean, structured text ready for LLM analysis and fact verification.
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
from pathlib import Path
from typing import Callable


TEXT_EXTENSIONS = {
    ".txt", ".md", ".markdown", ".json", ".yaml", ".yml", ".xml", ".log", ".rst",
}
HTML_EXTENSIONS = {".html", ".htm"}
PDF_EXTENSIONS = {".pdf"}
DOCX_EXTENSIONS = {".docx"}
SPREADSHEET_EXTENSIONS = {".csv", ".tsv", ".xlsx", ".xls"}
PPTX_EXTENSIONS = {".pptx"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".tif"}

SUPPORTED_EXTENSIONS = sorted(
    TEXT_EXTENSIONS
    | HTML_EXTENSIONS
    | PDF_EXTENSIONS
    | DOCX_EXTENSIONS
    | SPREADSHEET_EXTENSIONS
    | PPTX_EXTENSIONS
    | IMAGE_EXTENSIONS
)


class UnsupportedFileTypeError(ValueError):
    """Raised when an uploaded file has an unsupported extension."""


class MissingDependencyError(RuntimeError):
    """Raised when an optional parser package is not installed."""


def _decode_text(content: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1256", "latin-1"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("Could not decode text file with supported encodings.")


def _extract_html(content: bytes) -> str:
    raw = _decode_text(content)
    cleaned = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n\s*\n+", "\n\n", cleaned)
    return cleaned.strip()


def _extract_pdf(content: bytes) -> str:
    try:
        import fitz  # type: ignore

        with fitz.open(stream=content, filetype="pdf") as doc:
            pages = []
            for idx, page in enumerate(doc, start=1):
                txt = (page.get_text("text") or "").strip()
                if txt:
                    pages.append(f"--- Page {idx} ---\n{txt}")
            return "\n\n".join(pages)
    except ImportError:
        pass

    try:
        from pypdf import PdfReader  # type: ignore

        reader = PdfReader(io.BytesIO(content))
        pages = []
        for idx, page in enumerate(reader.pages, start=1):
            txt = (page.extract_text() or "").strip()
            if txt:
                pages.append(f"--- Page {idx} ---\n{txt}")
        return "\n\n".join(pages)
    except ImportError:
        pass

    try:
        import pdfplumber  # type: ignore

        pages = []
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            for idx, page in enumerate(pdf.pages, start=1):
                txt = (page.extract_text() or "").strip()
                if txt:
                    pages.append(f"--- Page {idx} ---\n{txt}")
        return "\n\n".join(pages)
    except ImportError as exc:
        raise MissingDependencyError(
            "PDF support requires 'pymupdf' or 'pypdf'. Install with: pip install pymupdf pypdf"
        ) from exc


def _extract_docx(content: bytes) -> str:
    try:
        from docx import Document  # type: ignore
    except ImportError as exc:
        raise MissingDependencyError(
            "DOCX support requires 'python-docx'. Install with: pip install python-docx"
        ) from exc

    doc = Document(io.BytesIO(content))
    parts: list[str] = []
    for p in doc.paragraphs:
        if p.text and p.text.strip():
            parts.append(p.text.strip())
    for table in doc.tables:
        for row in table.rows:
            cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
            if any(cells):
                parts.append(" | ".join(cells))
    return "\n".join(parts)


def _dataframe_to_report(df) -> str:
    df = df.dropna(how="all")
    cols = ", ".join(str(c) for c in df.columns)
    lines = [f"Columns ({len(df.columns)}): {cols}", f"Total Rows: {len(df)}", ""]
    head = df.head(50)
    lines.append("Data Rows:")
    lines.append(" | ".join(str(c) for c in head.columns))
    for _, row in head.iterrows():
        lines.append(" | ".join("" if str(v) == "nan" else str(v) for v in row.tolist()))
    return "\n".join(lines)


def _extract_spreadsheet(content: bytes, ext: str) -> str:
    if ext in {".csv", ".tsv"}:
        text = _decode_text(content)
        delimiter = "\t" if ext == ".tsv" else ","
        try:
            import pandas as pd  # type: ignore

            df = pd.read_csv(io.StringIO(text), sep=delimiter)
            return _dataframe_to_report(df)
        except ImportError:
            reader = csv.reader(io.StringIO(text), delimiter=delimiter)
            rows = [" | ".join(col.strip() for col in row) for row in reader if any(c.strip() for c in row)]
            return "\n".join(rows[:100])

    try:
        import pandas as pd  # type: ignore

        sheets = pd.read_excel(io.BytesIO(content), sheet_name=None)
        sections = []
        for sheet_name, df in sheets.items():
            if df.empty:
                continue
            sections.append(f"=== Sheet: {sheet_name} ===\n{_dataframe_to_report(df)}")
        return "\n\n".join(sections)
    except ImportError as exc:
        raise MissingDependencyError(
            "Excel support requires 'pandas' and 'openpyxl'. Install with: pip install pandas openpyxl"
        ) from exc


def _extract_pptx(content: bytes) -> str:
    try:
        from pptx import Presentation  # type: ignore
    except ImportError as exc:
        raise MissingDependencyError(
            "PPTX support requires 'python-pptx'. Install with: pip install python-pptx"
        ) from exc

    prs = Presentation(io.BytesIO(content))
    slides_out: list[str] = []
    for idx, slide in enumerate(prs.slides, start=1):
        chunks: list[str] = []
        for shape in slide.shapes:
            if getattr(shape, "has_text_frame", False):
                txt = shape.text_frame.text.strip()
                if txt:
                    chunks.append(txt)
            if getattr(shape, "has_table", False):
                for row in shape.table.rows:
                    cells = [c.text.strip() for c in row.cells]
                    if any(cells):
                        chunks.append(" | ".join(cells))
        if chunks:
            slides_out.append(f"--- Slide {idx} ---\n" + "\n".join(chunks))
    return "\n\n".join(slides_out)


def _extract_image(
    content: bytes,
    vision_extractor: Callable[[bytes], str] | None = None,
) -> str:
    if vision_extractor is not None:
        return vision_extractor(content)

    vision_model = os.getenv("INFOGRAPHIC_VISION_MODEL", "qwen2.5vl").strip()

    if vision_model:
        try:
            import base64
            import urllib.request

            ollama_url = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
            if ollama_url.endswith("/api/chat"):
                ollama_url = ollama_url[: -len("/api/chat")]
            payload = json.dumps({
                "model": vision_model,
                "prompt": (
                    "Extract all text, numbers, tables, labels, and key structured facts from this image "
                    "accurately so it can be turned into a factual infographic."
                ),
                "images": [base64.b64encode(content).decode("ascii")],
                "stream": False,
            }).encode("utf-8")
            req = urllib.request.Request(
                f"{ollama_url}/api/generate",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                txt = (data.get("response") or "").strip()
                if txt:
                    return txt
        except Exception:
            pass

    try:
        from PIL import Image
        import pytesseract  # type: ignore

        img = Image.open(io.BytesIO(content))
        return pytesseract.image_to_string(img).strip()
    except ImportError as exc:
        raise MissingDependencyError(
            "Image input requires either INFOGRAPHIC_VISION_MODEL (Ollama vision model like qwen2.5vl) "
            "or pytesseract OCR (pip install pytesseract)."
        ) from exc


def extract_text_from_bytes(
    content: bytes,
    filename: str,
    *,
    vision_extractor: Callable[[bytes], str] | None = None,
) -> str:
    """Extract clean readable text from any supported uploaded file."""
    if not filename:
        raise ValueError("No filename was provided.")
    if not content:
        raise ValueError("The uploaded file is empty.")

    ext = Path(filename).suffix.lower()

    if ext in TEXT_EXTENSIONS:
        text = _decode_text(content)
        if ext == ".json":
            try:
                parsed = json.loads(text)
                text = json.dumps(parsed, indent=2, ensure_ascii=False)
            except json.JSONDecodeError:
                pass
    elif ext in HTML_EXTENSIONS:
        text = _extract_html(content)
    elif ext in PDF_EXTENSIONS:
        text = _extract_pdf(content)
    elif ext in DOCX_EXTENSIONS:
        text = _extract_docx(content)
    elif ext in SPREADSHEET_EXTENSIONS:
        text = _extract_spreadsheet(content, ext)
    elif ext in PPTX_EXTENSIONS:
        text = _extract_pptx(content)
    elif ext in IMAGE_EXTENSIONS:
        text = _extract_image(content, vision_extractor=vision_extractor)
    else:
        raise UnsupportedFileTypeError(
            f"Unsupported file type '{ext or '(none)'}'. Supported types: {', '.join(SUPPORTED_EXTENSIONS)}"
        )

    cleaned = text.strip()
    if not cleaned:
        raise ValueError(f"The uploaded file '{filename}' contains no readable text.")
    return cleaned


def extract_text_from_file(
    file_path: str | Path,
    *,
    vision_extractor: Callable[[bytes], str] | None = None,
) -> str:
    """Read a local file from disk and extract structured text."""
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"File not found: {path}")
    return extract_text_from_bytes(path.read_bytes(), path.name, vision_extractor=vision_extractor)
