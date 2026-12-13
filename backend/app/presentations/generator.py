"""Presentation generation stages and the single generator factory."""

from collections.abc import Callable, Collection, Sequence
from pathlib import Path
from threading import Event

from app.core.config import settings
from app.database.models import Document, Notebook
from app.llm.base import LlmClient
from app.llm.cancellation import raise_if_cancelled
from app.llm.errors import LlmUnavailableError
from app.llm.ollama_client import OllamaJSONClient
from app.presentations.context.errors import ContextError
from app.presentations.context.llm_provider import LlmContextProvider
from app.presentations.context.schemas import ContextOptions, PresentationContext
from app.presentations.data import describe_sources, sources_from_documents
from app.presentations.image_assets import generate_images, needs_picture
from app.presentations.image_generator import ImageGenerator, get_image_generator
from app.presentations.image_prompts import (
    IMAGE_MODE_GENERATE,
    add_image_specs,
    generate_image_spec,
    slide_language,
)
from app.presentations.interfaces import ContextProvider, DeckGenerator, GenerationSources, ProgressCallback
from app.presentations.outline import generate_outline
from app.presentations.schemas.layouts import find_layout
from app.presentations.schemas.outline import PresentationOutlineResponse, SlideOutlineItem
from app.presentations.schemas.slide_content import PresentationContent, SlideContent, SourceChunk
from app.presentations.slide_content_agent import generate_presentation_content, generate_slide_content


class LocalLlmDeckGenerator:
    def __init__(
        self,
        client: LlmClient | None = None,
        check_ready: bool = True,
        context_provider: ContextProvider | None = None,
    ):
        self.client = client if client is not None else OllamaJSONClient(model_name=settings.presentation_model)
        self.check_ready = check_ready
        # The one place that chooses the context implementation; RAG-01 swaps it here.
        self.context_provider = context_provider or LlmContextProvider(self.client)


    def prepare(
        self,
        *,
        notebook: Notebook,
        options: dict,
        documents: Sequence[Document],
        cancel_event: Event | None = None,
    ) -> None:
        raise_if_cancelled(cancel_event)
        if self.check_ready:
            self.client.check_ready()
        raise_if_cancelled(cancel_event)

    def read_context(
        self,
        documents: Sequence[Document],
        *,
        options: dict | None = None,
        progress: ProgressCallback | None = None,
        cancel_event: Event | None = None,
        previous: PresentationContext | None = None,
        on_document=None,
    ) -> GenerationSources:
        raise_if_cancelled(cancel_event)
        options = options or {}
        context = self.context_provider.build(
            documents,
            options.get("topic", ""),
            ContextOptions(audience=options.get("audience") or "general audience", model_name=self.client.model_name),
            progress=progress,
            cancel_event=cancel_event,
            previous=previous,
            on_document=on_document,
        )
        sources = GenerationSources(context=context, data_files=sources_from_documents(documents))
        raise_if_cancelled(cancel_event)
        return sources


    def outline(
        self,
        options: dict,
        sources: GenerationSources,
        *,
        cancel_event: Event | None = None,
    ) -> PresentationOutlineResponse:
        raise_if_cancelled(cancel_event)
        return generate_outline(
            self.client,
            options,
            context=sources.context,
            data_catalog=describe_sources(sources.data_files),
            cancel_event=cancel_event,
        )

    def write_slides(
        self,
        options: dict,
        sources: GenerationSources,
        outline: PresentationOutlineResponse,
        *,
        progress: ProgressCallback,
        cancel_event: Event | None = None,
        previous: Sequence[SlideContent] = (),
        on_slide: Callable[[SlideContent, list[SlideContent]], None] | None = None,
    ) -> PresentationContent:
        raise_if_cancelled(cancel_event)
        deck = generate_presentation_content(
            outline,
            chunks_for_slide=chunks_for_slide(self.context_provider, sources.context),
            data_files=sources.data_files,
            style=options["style"],
            user_request=options["topic"],
            client=self.client,
            cancel_event=cancel_event,
            on_progress=lambda done, count: progress(f"content {done}/{count}"),
            previous=previous,
            on_slide=on_slide,
        )
        if options.get("image_mode") == IMAGE_MODE_GENERATE:  # IMG-03: the prompts only; IMG-05 draws the pictures
            deck = add_image_specs(
                deck,
                outline,
                client=self.client,
                cancel_event=cancel_event,
                on_progress=lambda done, count: progress(f"image prompts {done}/{count}"),
            )
        return deck

    def write_slide(
        self,
        options: dict,
        sources: GenerationSources,
        outline: PresentationOutlineResponse,
        slide_number: int,
        *,
        previous: SlideContent | None = None,
        cancel_event: Event | None = None,
    ) -> SlideContent:
        """JOB-06: write ONE slide again from the saved outline and context (the same steps write_slides uses).

        The slide keeps its number and its place in the outline. A picture is handled like this: with image_mode
        'generate' and a slide that wanted a generated picture (the outline asked for one, or the old slide had one) the
        picture prompt is written again and `asset_id` stays empty, so IMG-05 draws a new picture; any other picture the
        old slide had (an upload, a document figure) is kept when the new layout can still show it."""
        raise_if_cancelled(cancel_event)
        item = next((i for i in outline.slides if i.slide_number == slide_number), None)
        if item is None:
            raise ValueError(f"The outline has no slide {slide_number}.")
        slide = generate_slide_content(
            item,
            presentation_title=outline.presentation_title,
            audience=outline.target_audience,
            style=options["style"],
            user_request=options["topic"],
            chunks=self.context_provider.for_slide(sources.context, item),
            data_files=sources.data_files,
            client=self.client,
            cancel_event=cancel_event,
        )
        layout = find_layout(slide.layout_type)
        can_show = layout is not None and layout.supports_image and not slide.is_placeholder
        old = previous.image if previous is not None else None
        intent = item.image_intent
        wanted = (intent is not None and intent.mode == IMAGE_MODE_GENERATE) or (
            old is not None and old.mode == IMAGE_MODE_GENERATE
        )
        if options.get("image_mode") == IMAGE_MODE_GENERATE and wanted and can_show:
            spec, notes = generate_image_spec(
                self.client, slide, intent,
                deck_title=outline.presentation_title,
                language=slide_language([slide.title, *(b.text for b in slide.bullets)]),
                cancel_event=cancel_event,
            )
            warnings = [f"Slide {slide.slide_number} ('{slide.title}'): {note}" for note in notes]
            slide = slide.model_copy(update={"image": spec, "warnings": [*slide.warnings, *warnings]})
        elif old is not None and old.mode != IMAGE_MODE_GENERATE and old.wanted and can_show:
            slide = slide.model_copy(update={"image": old})
        return slide

    def draw_images(
        self,
        deck: PresentationContent,
        *,
        folder: Path,
        slide_numbers: Collection[int] | None = None,
        progress: Callable[[int, int], None] | None = None,
        on_image: Callable[[PresentationContent], None] | None = None,
        cancel_event: Event | None = None,
        image_generator: ImageGenerator | None = None,
    ) -> PresentationContent:
        """IMG-05: draw the pictures IMG-03 asked for. The language model leaves the GPU first and the picture model
        leaves it afterwards, so a small GPU never holds both."""
        folder = Path(folder)
        slides = [s for s in deck.slides if slide_numbers is None or s.slide_number in slide_numbers]
        if not any(needs_picture(slide, folder) for slide in slides):
            return deck
        image_generator = image_generator or get_image_generator()
        unload = getattr(self.client, "unload", None)
        if unload is not None:
            unload()
        try:
            return generate_images(
                deck,
                generator=image_generator,
                folder=folder,
                slide_numbers=slide_numbers,
                on_progress=progress,
                on_image=on_image,
                cancel_event=cancel_event,
            )
        finally:
            image_generator.unload()

    def generate(
        self,
        *,
        notebook: Notebook,
        options: dict,
        documents: Sequence[Document],
        progress: ProgressCallback,
        cancel_event: Event | None = None,
    ) -> PresentationContent:
        """Whole-deck API retained for direct callers and existing generator tests."""
        self.prepare(
            notebook=notebook,
            options=options,
            documents=documents,
            cancel_event=cancel_event,
        )
        progress("reading documents")
        sources = self.read_context(documents, options=options, progress=progress, cancel_event=cancel_event)       
        progress("outline")
        outline = self.outline(options, sources, cancel_event=cancel_event)
        progress(f"content 0/{len(outline.slides)}")
        return self.write_slides(
            options,
            sources,
            outline,
            progress=progress,
            cancel_event=cancel_event,
        )


def chunks_for_slide(
    provider: ContextProvider, context: PresentationContext
) -> Callable[[SlideOutlineItem], Sequence[SourceChunk]]:
    """Adapts for_slide(context, item) to the chunks_for_slide(item) callable that the slide writer accepts."""
    return lambda item: provider.for_slide(context, item)
 
 
def get_generator() -> DeckGenerator:
    """Single factory override point for production callers and tests."""
    return LocalLlmDeckGenerator()


def generation_error_message(exc: Exception) -> str:
    return str(exc) if isinstance(exc, (LlmUnavailableError, ContextError)) else f"{type(exc).__name__}: {exc}"
