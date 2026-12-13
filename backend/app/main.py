from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.infographic.router import router as infographic_router
from app.api import analysis, artifacts, auth, chat, documents, projects, presentations, query, rag_api
from app.api import presentation_slides
from app.core.config import settings
from app.core.exceptions import AppError
from app.core.logging import setup_logging
from app.database import models  # noqa: F401  (registers the tables for Alembic)
from app.services import file_storage, rag_service
from app.presentations import runner as presentation_runner 

import asyncio
import sys

if sys.platform == "win32":
    asyncio.set_event_loop_policy(
        asyncio.WindowsProactorEventLoopPolicy()
    )
# NOTE: the tables are created with Alembic ("alembic upgrade head"), not with
# Base.metadata.create_all(). Mixing the two makes Alembic fail with "table already exists".


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    file_storage.ensure_dirs()  # data/uploads and data/temporary
    presentation_runner.fail_interrupted_jobs()
    rag_service.recover_interrupted_documents()
    yield


app = FastAPI(title="Local Smart Notebook API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[
        "Content-Disposition",
        "X-Total-Count",
        "X-Infographic-Id",
        "X-User-Message-Id",
        "X-Assistant-Message-Id",
        "X-Artifact-Url",
    ],
)
app.include_router(infographic_router)
app.include_router(artifacts.router)

@app.exception_handler(AppError)
async def app_error_handler(_: Request, exc: AppError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


# One prefix for everything: change API_PREFIX in .env (for example /api/v1).
app.include_router(auth.router, prefix=settings.api_prefix)
app.include_router(analysis.router, prefix=settings.api_prefix)
app.include_router(projects.router, prefix=settings.api_prefix)
app.include_router(documents.router, prefix=settings.api_prefix)
app.include_router(chat.router, prefix=settings.api_prefix)
app.include_router(query.router, prefix=settings.api_prefix)
app.include_router(rag_api.router, prefix=f"{settings.api_prefix}/rag")
app.include_router(presentations.router, prefix=settings.api_prefix)
app.include_router(presentation_slides.router, prefix=settings.api_prefix)
if settings.api_prefix:
    app.include_router(artifacts.router, prefix=settings.api_prefix)
# Later tasks: query, summaries, analytics, ...

# One prefix for everything: change API_PREFIX in .env (for example /api/v1).
app.include_router(auth.router, prefix=settings.api_prefix)
app.include_router(analysis.router, prefix=settings.api_prefix)
app.include_router(projects.router, prefix=settings.api_prefix)
app.include_router(documents.router, prefix=settings.api_prefix)
app.include_router(chat.router, prefix=settings.api_prefix)
app.include_router(query.router, prefix=settings.api_prefix)
app.include_router(rag_api.router, prefix=f"{settings.api_prefix}/rag")
app.include_router(presentations.router, prefix=settings.api_prefix)
if settings.api_prefix:
    app.include_router(artifacts.router, prefix=settings.api_prefix)

@app.get("/")
def read_root():
    return {"message": "Local Smart Notebook Backend is running successfully!"}


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return Response(status_code=204)
