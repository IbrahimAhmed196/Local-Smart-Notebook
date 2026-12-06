"""Stage 2: generated outputs (charts, PPTX, reports, infographics)."""
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.artifacts import manager
from app.database.database import get_db
from app.database.models import Infographic

router = APIRouter(prefix="/artifacts", tags=["Artifacts"])


@router.get("/{path:path}", summary="Serve generated artifact file")
def get_artifact(path: str, db: Session = Depends(get_db)):
    try:
        file_path = manager.resolve(path)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid artifact path")

    if file_path.is_file():
        ext = file_path.suffix.lower()
        media_types = {
            ".png": "image/png",
            ".html": "text/html",
            ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            ".pdf": "application/pdf",
            ".txt": "text/plain",
        }
        media_type = media_types.get(ext, "application/octet-stream")
        return FileResponse(file_path, media_type=media_type)

    # Fallback: serve directly from SQLite `infographics.image_data` if disk cache is absent
    saved = db.scalar(select(Infographic).where(Infographic.file_path == path))
    if saved is not None and saved.image_data:
        return Response(content=saved.image_data, media_type=saved.mime_type or "image/png")

    raise HTTPException(status_code=404, detail="Artifact not found")
