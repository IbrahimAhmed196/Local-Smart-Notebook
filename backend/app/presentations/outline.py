"""Presentation outline generation and deterministic repairs."""

from collections.abc import Sequence
from threading import Event

from app.core.config import settings
from app.llm.base import LlmClient
from app.llm.cancellation import raise_if_cancelled
from app.llm.errors import LlmError, LlmInvalidOutputError
from app.presentations.context.schemas import PresentationContext
from app.presentations.data import SourceCatalog
from app.presentations.outline_validation import (
    data_hint_issue, is_sources_slide, outline_key, source_hint_ids, validate_outline,
)
from app.presentations.prompts.outline import MAX_IMAGE_SLIDES, build_outline_prompt
from app.presentations.schemas.layouts import DATA_LAYOUTS, DEFAULT_LAYOUT, find_layout
from app.presentations.schemas.outline import PresentationOutlineResponse, SlideOutlineItem


def generate_outline(
    client: LlmClient,
    options: dict,
    context: PresentationContext,
    data_catalog: Sequence[SourceCatalog] = (),
    *,
    cancel_event: Event | None = None,
) -> PresentationOutlineResponse:
    """Ask for a corrected outline twice before repairing the best usable draft."""
    bounds = minimum, maximum = _outline_slide_bounds(options)
    count = f"exactly {maximum}" if minimum == maximum else f"between {minimum} and {maximum}"
    prompt = build_outline_prompt(options, count, context, data_catalog)
    allowed_hints = source_hint_ids(context)
    best: PresentationOutlineResponse | None = None
    best_issues: list[str] = []
    feedback = ""
    for attempt in range(3):
        raise_if_cancelled(cancel_event)
        try:
            # outline = client.generate_json(
            #     prompt + feedback, PresentationOutlineResponse,
            #     temperature=settings.outline_temperature, num_ctx=settings.presentation_num_ctx,
            #     cancel_event=cancel_event,
            # 
               outline = client.generate_json(
                prompt + feedback,
                PresentationOutlineResponse,
                temperature=settings.outline_temperature,
                num_ctx=settings.presentation_num_ctx,
                num_predict=2048,
                repeat_penalty=1.1,
                cancel_event=cancel_event,
            )
        except LlmError as exc:
            raise_if_cancelled(cancel_event)
            if isinstance(exc, LlmInvalidOutputError) and attempt < 2:
                feedback = _correction([str(exc)])
                continue
            if best is None:
                if not isinstance(exc, LlmInvalidOutputError):
                    raise
                best = PresentationOutlineResponse(
                    presentation_title=options["topic"], target_audience=options["audience"], slides=[],
                )
                best_issues = validate_outline(
                    best, bounds, has_data=bool(data_catalog), data_catalog=data_catalog, allowed_hints=allowed_hints,
                )
            best_issues.append(f"The outline correction could not be completed ({exc}).")
            break

        raise_if_cancelled(cancel_event)
        issues = validate_outline(
            outline, bounds, has_data=bool(data_catalog), data_catalog=data_catalog, allowed_hints=allowed_hints,
        )
        if best is None or (not outline.slides, len(issues)) <= (not best.slides, len(best_issues)):
            best, best_issues = outline, issues
        if not issues:
            break
        feedback = _correction(issues)

    assert best is not None
    return clean_outline(
        best, options, has_data=bool(data_catalog),
        data_catalog=data_catalog, allowed_hints=allowed_hints, issues=best_issues,
    )


def _correction(issues: list[str]) -> str:
    return "\n\nOUTLINE CORRECTION\n- " + "\n- ".join(issues) + "\nReturn the entire corrected outline as JSON."


def clean_outline(
    outline: PresentationOutlineResponse,
    options: dict,
    has_data: bool,
    *,
    data_catalog: Sequence[SourceCatalog] | None = None,
    allowed_hints: set[str] | None = None,
    issues: list[str] | None = None,
) -> PresentationOutlineResponse:
    """Keep distinct content and restore the title and conclusion when necessary."""
    bounds = minimum, maximum = _outline_slide_bounds(options)
    if issues is None:
        issues = validate_outline(
            outline, bounds, has_data=has_data, data_catalog=data_catalog, allowed_hints=allowed_hints,
        )
    title = options.get("title") or outline.presentation_title.strip() or options["topic"]
    slides = [item for item in sorted(outline.slides, key=lambda item: item.slide_number) if not is_sources_slide(item)]
    opening = slides.pop(0) if slides and slides[0].layout_type != "conclusion" else SlideOutlineItem(
        slide_number=1, title=title, purpose="Introduce the topic.", layout_type="title",
    )
    opening = opening.model_copy(update={
        "title": title, "layout_type": "title", "data_hint": None, "purpose": opening.purpose.strip() or "Introduce the topic.",
    })
    ending = _conclusion(outline, slides, opening)

    titles = {outline_key(opening.title), outline_key(ending.title)}
    purposes = {outline_key(opening.purpose), outline_key(ending.purpose)}
    body = []
    for slide in slides:
        if slide.layout_type in ("title", "conclusion"):
            continue
        key_title, key_purpose = outline_key(slide.title), outline_key(slide.purpose)
        if not key_title or not key_purpose or key_title in titles or key_purpose in purposes:
            continue
        titles.add(key_title)
        purposes.add(key_purpose)
        body.append(slide)

    fixed = []
    for number, slide in enumerate([opening, *body[:maximum - 2], ending], start=1):
        layout_spec = find_layout(slide.layout_type, selectable_only=True)
        layout = layout_spec.name if layout_spec else DEFAULT_LAYOUT
        if layout in DATA_LAYOUTS and not has_data:
            layout = DEFAULT_LAYOUT
        hint = slide.data_hint
        if layout != slide.layout_type or data_hint_issue(slide, data_catalog):
            hint = None
        hints = [
            hint for hint in slide.source_hints if allowed_hints is None or hint.strip().casefold() in allowed_hints
        ]
        fixed.append(slide.model_copy(update={
            "slide_number": number, "layout_type": layout, "data_hint": hint, "source_hints": hints,
        }))
    fixed = _repair_image_intents(fixed, options)
    warnings = [f"Outline repair: {issue}" for issue in issues]
    if not warnings and len(fixed) < len(outline.slides):
        warnings.append("Outline repair: Removed a duplicate slide after applying the requested title.")
    if len(fixed) < minimum:
        warnings.append(f"The outline has {len(fixed)} usable slides after repair. The requested minimum was {minimum}.")
    return outline.model_copy(update={
        "presentation_title": title,
        "target_audience": outline.target_audience or options["audience"],
        "slides": fixed,
        "warnings": warnings,
    })


def _repair_image_intents(slides: list[SlideOutlineItem], options: dict) -> list[SlideOutlineItem]:
    """IMG-03: keep an image_intent only when pictures are wanted, it asks for a generated picture with a description,
    and the slide's layout can draw one. The first MAX_IMAGE_SLIDES survive."""
    wanted = options.get("image_mode") == "generate"
    kept = 0
    repaired = []
    for slide in slides:
        intent = slide.image_intent
        layout = find_layout(slide.layout_type)
        keep = (
            wanted
            and intent is not None
            and intent.mode == "generate"
            and bool(intent.prompt)
            and layout is not None
            and layout.supports_image
            and kept < MAX_IMAGE_SLIDES
        )
        kept += keep
        repaired.append(slide if keep or intent is None else slide.model_copy(update={"image_intent": None}))
    return repaired


def _conclusion(
    outline: PresentationOutlineResponse, slides: Sequence[SlideOutlineItem], opening: SlideOutlineItem
) -> SlideOutlineItem:
    arabic = (outline.language or "").lower().split("-")[0] == "ar"
    ending = next((slide for slide in reversed(slides) if slide.layout_type == "conclusion"), None)
    if ending is None:
        ending = SlideOutlineItem(slide_number=0, title="", purpose="", layout_type="conclusion")
    title = ending.title.strip()
    if not title or outline_key(title) == outline_key(opening.title):
        title = "الخلاصة" if arabic else "Conclusion"
        if outline_key(title) == outline_key(opening.title):
            title = "أهم النتائج" if arabic else "Key Takeaways"
    purpose = ending.purpose.strip()
    if not purpose or outline_key(purpose) == outline_key(opening.purpose):
        purpose = "لخّص النتائج الرئيسية التي تدعمها المصادر." if arabic else "Summarize the main findings from the supplied sources."
    return ending.model_copy(update={"title": title, "purpose": purpose})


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

