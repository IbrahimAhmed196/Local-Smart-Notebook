"""Presentation outline generation and deterministic repairs."""

from collections.abc import Sequence
from threading import Event

from app.core.config import settings
from app.llm.base import LlmClient
from app.presentations.prompts.outline import LAYOUT_NOTES, OUTLINE_PROMPT
from app.presentations.prompts.slide_content import render_data_files

# Week 6 presentation edits (ARC-06): which layouts need a spreadsheet comes from the layout registry.
from app.presentations.schemas.layouts import DATA_LAYOUTS, SLIDE_LAYOUTS, get_layout
from app.presentations.schemas.slide_content import SourceChunk
from app.presentations.schemas.outline import PresentationOutlineResponse


def generate_outline(
    client: LlmClient,
    options: dict,
    chunks: Sequence[SourceChunk],
    data_names: Sequence[str],
    catalog: Sequence = (),
    *,
    cancel_event: Event | None = None,
) -> PresentationOutlineResponse:
    """Generate an outline and apply the existing deterministic repairs.

    Week 6 presentation edits (DAT-05): catalog is what describe_sources() returns for the notebook's spreadsheets
    (row counts, columns, labels, ranges). The outline step sees the same DATA FILES text as the slide writer, so it
    plans charts and tables around columns that really exist."""
    layouts = [layout for layout in SLIDE_LAYOUTS if data_names or layout not in DATA_LAYOUTS]

    if data_names:
        data_note = f"- Use chart or table only to show numbers from: {', '.join(data_names)}."
        catalog_text = render_data_files(catalog)
        if catalog_text:  # DAT-05
            data_note += (
                "\n- For a chart or table slide, name in its purpose the columns of DATA FILES that it uses."
                + catalog_text.rstrip("\n")
            )
    else:
        data_note = "- There are no spreadsheets, so do not use chart or table."

    excerpts = (
        "\n".join(
            f"- ({chunk.filename}{f', page {chunk.page}' if chunk.page else ''}) {chunk.text[:300]}"
            for chunk in chunks[:6]
        )
        or "(No document text was found. Use the topic only.)"
    )

    minimum, maximum = _outline_slide_bounds(options)
    count = f"exactly {maximum}" if minimum == maximum else f"between {minimum} and {maximum}"
    layout_notes = "".join(f"{LAYOUT_NOTES[layout]}\n" for layout in layouts if layout in LAYOUT_NOTES)
    prompt = OUTLINE_PROMPT.format(
        topic=options["topic"],
        count=count,
        audience=options["audience"],
        style=options["style"],
        layouts=", ".join(layouts),
        layout_notes=layout_notes,
        deck_title_chars=get_layout("title").max_title_chars,
        slide_title_chars=get_layout("bullet_points").max_title_chars,
        data_note=data_note,
        excerpts=excerpts,
    )

    outline = client.generate_json(
        prompt,
        PresentationOutlineResponse,
        temperature=settings.outline_temperature,
        num_ctx=settings.presentation_num_ctx,
        cancel_event=cancel_event,
    )

    return clean_outline(
        outline,
        options,
        has_data=bool(data_names),
    )


def clean_outline(
    outline: PresentationOutlineResponse,
    options: dict,
    has_data: bool,
) -> PresentationOutlineResponse:
    """Repair slide count, numbering, title and spreadsheet-only layouts."""
    minimum, maximum = _outline_slide_bounds(options)

    slides = sorted(
        outline.slides,
        key=lambda slide: slide.slide_number,
    )[:maximum]

    if not slides:
        raise ValueError("The model returned an outline without any slides.")

    if len(slides) < minimum:
        expected = str(minimum) if minimum == maximum else f"{minimum} to {maximum}"
        raise ValueError(f"Expected {expected} outline slides, received {len(slides)}.")

    fixed = []

    for number, slide in enumerate(slides, start=1):
        layout = (slide.layout_type or "").strip().lower().replace(" ", "_")

        if number == 1:
            layout = "title"
        elif layout in DATA_LAYOUTS and not has_data:
            layout = "bullet_points"
            slide = slide.model_copy(update={"data_hint": None})  # OUT-01: no spreadsheet, so no data intent

        updates = {
            "slide_number": number,
            "layout_type": layout,
        }

        if number == 1:
            updates["title"] = options.get("title") or outline.presentation_title

        fixed.append(slide.model_copy(update=updates))

    # OUT-01: model_copy keeps the v2 fields (language, sections) that the repair does not touch.
    return outline.model_copy(
        update={
            "presentation_title": options.get("title") or outline.presentation_title,
            "target_audience": outline.target_audience or options["audience"],
            "slides": fixed,
        }
    )


def _outline_slide_bounds(options: dict) -> tuple[int, int]:
    """Reserve one slide for Sources when that option is enabled."""
    count = options.get("num_slides", settings.presentation_slide_default)
    if count is None or count == "auto":
        minimum = options.get("min_slides") or settings.min_presentation_slides
        maximum = options.get("max_slides") or settings.max_presentation_slides
    else:
        minimum = maximum = int(count)

    reserved = 1 if options.get("include_sources_slide", True) else 0
    if minimum - reserved < 2:
        raise ValueError("Allow at least two content slides plus the optional Sources slide.")
    return minimum - reserved, maximum - reserved
