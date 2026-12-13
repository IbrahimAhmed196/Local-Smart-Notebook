"""Contracts between presentation pipeline components.

These contracts are adopted incrementally after ARC-01.
Type-only imports avoid loading database and spreadsheet dependencies
when this module is imported.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from pathlib import Path
from threading import Event
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from app.database.models import Document, Notebook
    from app.llm.base import LlmClient
    from app.presentations.context.schemas import (
        ContextOptions,
        PresentationContext,
    )
    from app.presentations.data import DataSource, SourceCatalog
    from app.presentations.schemas.slide_content import PresentationContent, SlideContent, SourceChunk
    from app.presentations.schemas.outline import (
        PresentationOutlineResponse,
        SlideOutlineItem,
    )


# Preserve today's progress format until JOB-02 introduces its replacement.
ProgressCallback = Callable[[str], None]


class ContextProvider(Protocol):
    """Build context and select the evidence available to each slide.

    Context is passed explicitly so selection can also work with context
    restored from storage.
    """

    def build(
        self,
        documents: Sequence[Document],
        topic: str,
        options: ContextOptions | None = None,
        *,
        progress: ProgressCallback | None = None,
        cancel_event: Event | None = None,
        # CTX-07: previous=... and on_document=... (do not pass before then)
        previous: PresentationContext | None = None,
        on_document: Callable[[PresentationContext], None] | None = None,
    ) -> PresentationContext: ...


    def for_slide(
        self,
        context: PresentationContext,
        item: SlideOutlineItem,
    ) -> list[SourceChunk]: ...


class OutlineGenerator(Protocol):
    """Generate an outline from extracted context and the spreadsheet catalog."""

    def __call__(
        self,
        client: LlmClient,
        options: dict,
        context: PresentationContext,
        data_catalog: Sequence[SourceCatalog] = (),
        *,
        cancel_event: Event | None = None,
    ) -> PresentationOutlineResponse: ...


class SlideWriter(Protocol):
    """Callable interface for generate_presentation_content."""

    def __call__(
        self,
        outline: PresentationOutlineResponse,
        *,
        chunks_for_slide: (Callable[[SlideOutlineItem], Sequence[SourceChunk]] | None) = None,
        data_files: Sequence[DataSource] = (),
        style: str | None = None,
        user_request: str = "",
        client: LlmClient | None = None,
        on_progress: Callable[[int, int], None] | None = None,
        cancel_event: Event | None = None,
        # JOB-03: slides finished by an earlier run, and a hook called after every slide written now
        previous: Sequence[SlideContent] = (),
        on_slide: Callable[[SlideContent, list[SlideContent]], None] | None = None,
    ) -> PresentationContent: ...


@dataclass(frozen=True)
class GenerationSources:
    """What the context step produced: extracted facts (CTX-04) and the spreadsheets."""
 
    context: PresentationContext
    data_files: Sequence[DataSource]

class DeckGenerator(Protocol):
    """Generation stages used by the runner, plus a whole-deck convenience API."""

    def prepare(
        self,
        *,
        notebook: Notebook,
        options: dict,
        documents: Sequence[Document],
        cancel_event: Event | None = None,
    ) -> None: ...

    def read_context(
        self,
        documents: Sequence[Document],
        *,
        options: dict | None = None,
        progress: ProgressCallback | None = None,
        cancel_event: Event | None = None,
        # CTX-07: previous=... and on_document=... (do not pass before then)
        previous: PresentationContext | None = None,
        on_document: Callable[[PresentationContext], None] | None = None,
    ) -> GenerationSources: ...


    def outline(
        self,
        options: dict,
        sources: GenerationSources,
        *,
        cancel_event: Event | None = None,
    ) -> PresentationOutlineResponse: ...

    def write_slides(
        self,
        options: dict,
        sources: GenerationSources,
        outline: PresentationOutlineResponse,
        *,
        progress: ProgressCallback,
        cancel_event: Event | None = None,
        # JOB-03: slides finished by an earlier run, and a hook called after every slide written now
        previous: Sequence[SlideContent] = (),
        on_slide: Callable[[SlideContent, list[SlideContent]], None] | None = None,
    ) -> PresentationContent: ...

    def write_slide(
        self,
        options: dict,
        sources: GenerationSources,
        outline: PresentationOutlineResponse,
        slide_number: int,
        *,
        previous: SlideContent | None = None,
        cancel_event: Event | None = None,
    ) -> SlideContent: ...

    def draw_images(
        self,
        deck: PresentationContent,
        *,
        folder: Path,
        slide_numbers: Collection[int] | None = None,
        progress: Callable[[int, int], None] | None = None,
        on_image: Callable[[PresentationContent], None] | None = None,
        cancel_event: Event | None = None,
    ) -> PresentationContent: ...

    def generate(
        self,
        *,
        notebook: Notebook,
        options: dict,
        documents: Sequence[Document],
        progress: ProgressCallback,
        cancel_event: Event | None = None,
    ) -> PresentationContent: ...
