"""Write presentation slide content, validate citations, and resolve spreadsheet data."""

import logging
import re
from threading import Event
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from app.core.config import settings
from app.llm.cancellation import raise_if_cancelled
from app.llm.errors import LlmError, LlmInvalidOutputError
from app.llm.ollama_client import OllamaJSONClient
from app.presentations.bullet_constraints import review_text
from app.presentations.citation_validator import (
    collect_source_ids,
    find_invalid_source_ids,
    strip_invalid_source_ids,
)

# Week 6 presentation edits (DAT-02 / DAT-06): check_chart / check_table return issues, and the data facts come
# from the tool.
from app.presentations.data import (
    CheckResult,
    DataFact,
    DataSource,
    Issue,
    SlideDataError,
    check_chart,
    check_table,
    clear_sheet_cache,
    compute_chart_facts,
    compute_table_facts,
    describe_sources,
)
from app.presentations.outline_validation import data_hint_issue, outline_key
from app.presentations.prompts.slide_content import build_slide_prompt
from app.presentations.schemas.layouts import DATA_LAYOUTS, DEFAULT_LAYOUT, find_layout, get_layout
from app.presentations.schemas.slide_content import (
    Bullet,
    ChartData,
    Citation,
    PresentationContent,
    SlideContent,
    SlideContentDraft,
    SourceChunk,
    StatItem,
)
from app.presentations.schemas.outline import PresentationOutlineResponse, SlideOutlineItem

log = logging.getLogger(__name__)
TEMPERATURE = settings.slide_temperature
NUM_CTX = settings.presentation_num_ctx
MAX_ATTEMPTS = settings.slide_max_attempts
MAX_SOURCES_PER_SLIDE = 6
ChunksForSlide = Callable[[SlideOutlineItem], Sequence[SourceChunk]]


def generate_presentation_content(
    outline: PresentationOutlineResponse,
    *,
    chunks_for_slide: Optional[ChunksForSlide] = None,
    data_files: Sequence[DataSource] = (),
    style: Optional[str] = None,
    user_request: str = "",
    client=None,
    on_progress: Optional[Callable[[int, int], None]] = None,
    cancel_event: Event | None = None,
    previous: Sequence[SlideContent] = (),
    on_slide: Optional[Callable[[SlideContent, List[SlideContent]], None]] = None,
) -> PresentationContent:
    """Write every slide in outline order.

    JOB-03 checkpoints: `previous` are slides finished by an earlier run (matched by slide_number); they are kept and
    not written again. `on_slide(slide, deck_slides)` is called after every slide that is written now, with all the
    slides the deck has at that moment (the finished ones, this one, and the kept ones still to come), so the caller
    can store them before the next slide starts."""
    raise_if_cancelled(cancel_event)
    client = client if client is not None else OllamaJSONClient(model_name=settings.presentation_model)
    items = sorted(outline.slides, key=lambda s: s.slide_number)
    slides: List[SlideContent] = []
    kept = {slide.slide_number: slide for slide in previous}
    clear_sheet_cache()
    try:
        for done, item in enumerate(items, start=1):
            raise_if_cancelled(cancel_event)
            if item.slide_number in kept:
                slides.append(kept[item.slide_number])
            else:
                chunks = chunks_for_slide(item) if chunks_for_slide else []
                slide = generate_slide_content(
                    item,
                    presentation_title=outline.presentation_title,
                    audience=outline.target_audience,
                    style=style,
                    user_request=user_request,
                    chunks=chunks,
                    data_files=data_files,
                    client=client,
                    cancel_event=cancel_event,
                )
                slides.append(slide)
                if on_slide:
                    later = [kept[i.slide_number] for i in items[done:] if i.slide_number in kept]
                    on_slide(slide, [*slides, *later])
            if on_progress:
                on_progress(done, len(items))
    finally:
        clear_sheet_cache()
    return PresentationContent(
        presentation_title=outline.presentation_title,
        target_audience=outline.target_audience,
        slides=slides,
        warnings=outline.warnings,
    )


def generate_slide_content(
    item: SlideOutlineItem,
    *,
    presentation_title: str,
    audience: str,
    style: Optional[str] = None,
    user_request: str = "",
    chunks: Sequence[SourceChunk] = (),
    data_files: Sequence[DataSource] = (),
    client=None,
    cancel_event: Event | None = None,
) -> SlideContent:
    """Write one slide. A slide that came out empty (a stat_highlight whose figures are not in the sources, a model
    answer without bullets) is written once more as a plain bullet_points slide before it is left as a placeholder."""
    arguments = dict(
        presentation_title=presentation_title, audience=audience, style=style, user_request=user_request,
        chunks=chunks, data_files=data_files, client=client, cancel_event=cancel_event,
    )
    slide = _generate_slide_once(item, **arguments)
    if not _is_empty(slide):
        return slide
    raise_if_cancelled(cancel_event)
    layout = item.layout_type if item.layout_type == "conclusion" else DEFAULT_LAYOUT
    retry = _generate_slide_once(item.model_copy(update={"layout_type": layout, "data_hint": None}), **arguments)
    if _is_empty(retry):
        return slide  # the first answer already explains what went wrong
    note = f"The first attempt ({item.layout_type}) produced no usable content, so the slide was written again as {layout}."
    return retry.model_copy(update={"warnings": [*retry.warnings, _tag(item, note)]})


def _is_empty(slide: SlideContent) -> bool:
    """A placeholder, or a text slide without a single bullet."""
    return slide.is_placeholder or (
        slide.layout_type in ("bullet_points", "two_columns", "comparison", "conclusion") and not slide.bullets
    )


def _generate_slide_once(
    item: SlideOutlineItem,
    *,
    presentation_title: str,
    audience: str,
    style: Optional[str] = None,
    user_request: str = "",
    chunks: Sequence[SourceChunk] = (),
    data_files: Sequence[DataSource] = (),
    client=None,
    cancel_event: Event | None = None,
) -> SlideContent:
    """Write one slide; cancellation propagates to the caller."""
    raise_if_cancelled(cancel_event)
    client = client if client is not None else OllamaJSONClient(model_name=settings.presentation_model)
    layout, warnings = _normalise_layout(item.layout_type)
    planned_data = layout in DATA_LAYOUTS
    catalog = []
    if layout in DATA_LAYOUTS:
        catalog = describe_sources(data_files)
        if not catalog:
            warnings.append(f"No spreadsheet is available for a {layout} slide, so bullet_points was used.")
            layout = DEFAULT_LAYOUT
    elif get_layout(layout).optional_data:  # OUT-04: a stat_highlight slide may also take its figures from a spreadsheet
        catalog = describe_sources(data_files)  # empty is fine: the figures then come from the documents

    shown = _prepare_sources(chunks)

    spec = get_layout(layout)

    fallback_instruction = (
        "\n\nDATA FALLBACK\nWrite a normal bullet slide for the same topic using the supplied text evidence. "
        "Keep chart and table null. The purpose describes the task. Write findings the audience can read."
    )

    def request(feedback: str = "", facts: Sequence[DataFact] = ()) -> SlideContentDraft:
        raise_if_cancelled(cancel_event)
        prompt = build_slide_prompt(
            presentation_title=presentation_title,
            audience=audience,
            style=style,
            user_request=user_request,
            slide_number=item.slide_number,
            title=item.title,
            purpose=item.purpose,
            layout=layout,
            sources=shown,
            catalog=catalog,
            facts=facts,
            data_hint=item.data_hint if catalog and layout == item.layout_type and not data_hint_issue(item, catalog) else None,
            feedback=(fallback_instruction if planned_data and layout == DEFAULT_LAYOUT else "") + feedback,
        )
        answer = client.generate_json(
            prompt, SlideContentDraft, temperature=TEMPERATURE, num_ctx=NUM_CTX, cancel_event=cancel_event
        )
        raise_if_cancelled(cancel_event)
        return answer

    draft: Optional[SlideContentDraft] = None
    data_result = None
    if layout in DATA_LAYOUTS:
        try:
            draft, data_result, problem = _request_data_slide(request, layout, data_files)
        except LlmError as exc:
            raise_if_cancelled(cancel_event)
            log.exception("Slide %s: the LLM call failed", item.slide_number)
            return _fallback_slide(item, layout, warnings, str(exc), 1)
        if problem:
            warnings.append(f"{layout.capitalize()} dropped: {problem} The correction did not resolve the data error.")
            layout, catalog = DEFAULT_LAYOUT, []
            spec = get_layout(layout)

    feedback = ""
    text_retry_used = False
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            if draft is None or feedback:
                answer = request(feedback)
                # Content-only retries keep the specification that already passed the data checks.
                if data_result is not None:
                    answer = answer.model_copy(update={layout: getattr(draft, layout)})
                draft = answer
        except LlmError as exc:
            raise_if_cancelled(cancel_event)
            log.exception("Slide %s: the LLM call failed", item.slide_number)
            if draft is None:
                return _fallback_slide(item, layout, warnings, str(exc), attempt)
            warnings.append(f"The model could not revise the draft ({exc}); the previous draft was kept.")
            break

        invalid = find_invalid_source_ids(_cited(draft), shown.keys())
        if planned_data and layout == DEFAULT_LAYOUT:
            draft = _remove_purpose_bullet(item, draft)
        _, text_issues = review_text(item.title, draft, spec)
        if attempt == MAX_ATTEMPTS:
            break
        feedback = _correction(invalid, list(shown.keys())) if invalid else ""
        if text_issues and not text_retry_used:
            feedback += _text_feedback(text_issues)
            text_retry_used = True
        if not feedback:
            break

    # Week 6 presentation edits (DAT-06): the model chose the chart / table without seeing it. Now that Python can
    # build it, compute the facts and let the model write the bullets again from them (a second, short model call).
    facts: List[DataFact] = []
    if (data_result is not None or spec.optional_data) and settings.presentation_slide_data_facts:
        facts = _data_facts(layout, draft, data_files, data_result)
        if facts:
            try:
                again = request(facts=facts)
            except LlmError as exc:
                raise_if_cancelled(cancel_event)
                log.exception("Slide %s: the LLM call with the data facts failed", item.slide_number)
                warnings.append(f"The data facts could not be used ({exc}); the first bullets were kept.")
                facts = []
            else:  # only the words change: the chart / table choice and the layout stay as they were
                _, text_issues = review_text(item.title, again, spec)
                if text_issues and not text_retry_used and MAX_ATTEMPTS > 1:
                    try:
                        again = request(_text_feedback(text_issues), facts)
                    except LlmError as exc:
                        raise_if_cancelled(cancel_event)
                        log.exception("Slide %s: the LLM call to revise the data-facts draft failed", item.slide_number)
                        warnings.append(f"The model could not revise the data-facts draft ({exc}).")
                again, text_issues = review_text(item.title, again, spec)
                if text_issues:
                    warnings.append(_text_warning(text_issues))
                if spec.min_bullets and not again.bullets and draft.bullets:
                    warnings.append("The data-facts draft provided no usable bullets, so the first bullets were kept.")
                update = {
                    "bullets": again.bullets or draft.bullets,
                    "speaker_notes": again.speaker_notes or draft.speaker_notes,
                }
                if layout == "stat_highlight":  # OUT-04: the figures are what this second answer is for
                    update["stats"] = again.stats or draft.stats
                draft = draft.model_copy(update=update)

    return _finish_slide(
        item, layout, draft, shown, data_files, warnings, facts,
        data_result=data_result, data_fallback=planned_data and layout == DEFAULT_LAYOUT,
    )


def _finish_slide(
    item: SlideOutlineItem,
    layout: str,
    draft: SlideContentDraft,
    shown: Dict[str, SourceChunk],
    data_files: Sequence[DataSource],
    warnings: List[str],
    facts: Sequence[DataFact] = (),  # Week 6 presentation edits (DAT-06): the data facts the bullets may cite
    *,
    data_result: CheckResult | None = None,
    data_fallback: bool = False,
) -> SlideContent:
    warnings = list(warnings)
    valid_ids = list(shown.keys()) + [fact.fact_id for fact in facts]  # DAT-06: a bullet may cite D1, D2 ...
    invalid = find_invalid_source_ids(_cited(draft), valid_ids)
    if invalid:
        warnings.append("Removed source ids that were not supplied for this slide: " + ", ".join(invalid))

    # OUT-02: a comparison needs the name of both sides; without them it is a plain two-column slide.
    left_title = right_title = None
    if layout == "comparison":
        left_title, right_title = _side_titles(item, draft, get_layout(layout), warnings)
        if not (left_title and right_title):
            warnings.append("The comparison has no title for both sides, so two_columns was used.")
            layout = get_layout(layout).fallback
            left_title = right_title = None

    spec = get_layout(layout)
    text, issues = review_text(item.title, draft, spec)
    if issues:
        warnings.append(_text_warning(issues))
    bullets = strip_invalid_source_ids(text.bullets, valid_ids)
    right_bullets = strip_invalid_source_ids(text.right_bullets, valid_ids)
    if layout == "comparison" and len(bullets) != len(right_bullets):
        warnings.append(f"The two sides have different numbers of points ({len(bullets)} and {len(right_bullets)}).")
    next_steps = strip_invalid_source_ids(text.next_steps, valid_ids)
    facts_by_id = {fact.fact_id: fact for fact in facts}
    stats = _clean_stats(draft.stats, spec, shown, facts_by_id, valid_ids, warnings) if layout == "stat_highlight" else []

    chart = data_result.data if data_result is not None and layout == "chart" else None
    table = data_result.data if data_result is not None and layout == "table" else None
    if data_result is not None:
        warnings.extend(_issue_text(issue) for issue in data_result.warnings)
    problem = None
    if layout == "stat_highlight":
        if (draft.chart or draft.table) and not facts and settings.presentation_slide_data_facts:
            warnings.append("The spreadsheet data named for the figures could not be used, so no data fact was available.")
        if not stats:  # OUT-04: no figure is backed by a source, so there is no stat slide
            problem = "No figure of the stat slide could be traced to a source."
    if problem:
        warnings.append(problem)
        layout = DEFAULT_LAYOUT
        facts = []  # no chart or table, so there is nothing for a fact to describe ...
        facts_by_id = {}
        stats = []
        next_steps = []
        bullets = strip_invalid_source_ids(bullets, shown.keys())  # ... and no bullet may cite one
        right_bullets = strip_invalid_source_ids(right_bullets, shown.keys())
        fallback = text.model_copy(update={"bullets": bullets, "right_bullets": right_bullets, "next_steps": []})
        text, issues = review_text(item.title, fallback, get_layout(layout))
        if issues:
            warnings.append(_text_warning(issues))
        bullets, right_bullets = text.bullets, text.right_bullets
    if (data_fallback or problem) and not bullets:
        return _placeholder(item, layout, warnings + ["No usable fallback content was produced. This placeholder slide needs attention."])
    # A conclusion restates the deck, so a missing citation there is not worth a warning on every deck.
    if shown and layout != "conclusion":
        uncited = sum(1 for b in bullets + right_bullets if not b.source_ids)
        if uncited:
            warnings.append(f"{uncited} bullet(s) have no citation.")

    warnings.extend(_numbers_not_in_facts(bullets + right_bullets, shown, facts_by_id))
    origin = _data_origin(draft, data_files, chart, table, layout, facts)  # (source label, document_id) of the data
    citations = []
    for alias in collect_source_ids(bullets + right_bullets + next_steps + stats):
        if alias in facts_by_id:  # DAT-06: a data fact is cited like a source; its text travels with the citation
            fact = facts_by_id[alias]
            citations.append(
                Citation(
                    source_id=_fact_real_id(item, fact),
                    document_id=origin[1],
                    filename=origin[0],
                    text=fact.text,
                )
            )
        else:
            chunk = shown[alias]
            citations.append(
                Citation(
                    source_id=chunk.chunk_id,
                    document_id=chunk.document_id,
                    filename=chunk.filename,
                    page=chunk.page,
                )
            )
    real_ids = {alias: chunk.chunk_id for alias, chunk in shown.items()}
    real_ids.update({fact.fact_id: _fact_real_id(item, fact) for fact in facts})
    return SlideContent(
        slide_number=item.slide_number,
        title=item.title,
        layout_type=layout,
        subtitle=text.subtitle,
        bullets=_real_ids(bullets, real_ids),
        right_bullets=_real_ids(right_bullets, real_ids),
        speaker_notes=draft.speaker_notes.strip(),
        chart=chart,
        table=table,
        left_title=left_title,
        right_title=right_title,
        next_steps=_real_ids(next_steps, real_ids),
        stats=[stat.model_copy(update={"source_ids": [real_ids[a] for a in stat.source_ids]}) for stat in stats],
        citations=citations,
        warnings=[_tag(item, w) for w in warnings],
    )


def _cited(draft: SlideContentDraft) -> list:
    """Everything on a draft that carries source ids: bullets, next steps and stat figures."""
    return [*draft.bullets, *draft.right_bullets, *draft.next_steps, *draft.stats]


def _remove_purpose_bullet(item: SlideOutlineItem, draft: SlideContentDraft) -> SlideContentDraft:
    purpose = outline_key(item.purpose)
    return draft.model_copy(update={
        "bullets": [bullet for bullet in draft.bullets if outline_key(bullet.text.strip().lstrip("•")) != purpose]
    })


def _tag(item: SlideOutlineItem, message: str) -> str:
    return f"Slide {item.slide_number} ('{item.title}'): {message}"


def _fallback_slide(item: SlideOutlineItem, layout: str, warnings: List[str], reason: str, attempts: int) -> SlideContent:
    return _placeholder(item, layout, warnings + [
        f"The model call failed after {attempts} attempt(s). This placeholder slide needs attention. Reason: {reason}",
    ])


def _placeholder(item: SlideOutlineItem, layout: str, warnings: List[str]) -> SlideContent:
    layout = "title" if layout == "title" else DEFAULT_LAYOUT
    return SlideContent(
        slide_number=item.slide_number,
        title=item.title,
        layout_type=layout,
        is_placeholder=True,
        warnings=[_tag(item, w) for w in warnings],
    )


def _normalise_layout(raw: str) -> Tuple[str, List[str]]:
    spec = find_layout(raw, selectable_only=True)
    if spec is not None:
        return spec.name, []
    return DEFAULT_LAYOUT, [f"Unknown layout '{raw}', so {DEFAULT_LAYOUT} was used."]


def _prepare_sources(chunks: Sequence[SourceChunk]) -> Dict[str, SourceChunk]:
    shown: Dict[str, SourceChunk] = {}
    for number, chunk in enumerate(list(chunks)[:MAX_SOURCES_PER_SLIDE], start=1):
        shown[f"S{number}"] = chunk
    return shown


def _text_feedback(issues: list[str]) -> str:
    return "\nTEXT CORRECTION:\n- " + "\n- ".join(issues) + "\nWrite the whole answer again using distinct, supported points."


def _text_warning(issues: list[str]) -> str:
    return "Slide text constraints were handled where possible. " + ". ".join(issues) + "."


def _real_ids(bullets: Sequence[Bullet], real_ids: Dict[str, str]) -> List[Bullet]:
    """Swap the short ids (S1, D1 ...) back for the real ids, so the JSON points at real chunks and facts."""
    return [Bullet(text=b.text, source_ids=[real_ids[a] for a in b.source_ids]) for b in bullets]


# Week 6 presentation edits (DAT-02): a chart / table issue becomes the text of a slide warning.
def _issue_text(issue: Issue) -> str:
    return f"{issue.message} {issue.hint}".strip()


def _request_data_slide(
    request: Callable[[str], SlideContentDraft], layout: str, data_files: Sequence[DataSource],
) -> tuple[SlideContentDraft | None, CheckResult | None, str]:
    """Give the model one chance to correct its specification against the catalog."""
    feedback = ""
    validator = check_chart if layout == "chart" else check_table
    for _ in range(2):
        try:
            draft = request(feedback)
            spec = getattr(draft, layout)
            if spec is None:
                problem = f"The model did not choose any data for the {layout}."
            else:
                result = validator(spec, data_files)
                if result.ok:
                    return draft, result, ""
                problem = " ".join(_issue_text(issue) for issue in result.errors)
        except (LlmInvalidOutputError, SlideDataError) as exc:
            problem = str(exc)
        feedback = (
            f"\n\n{layout.upper()} CORRECTION\n{problem}\n"
            "Return the complete corrected draft. Use the exact document ID, sheet, and columns from one listed sheet "
            "in DATA FILES. Check the columns used by filters and sort as well."
        )
    return None, None, problem


# Week 6 presentation edits (DAT-06): facts about the chart / table the model just chose.
def _data_facts(
    layout: str, draft: SlideContentDraft, data_files: Sequence[DataSource], result: CheckResult | None,
) -> List[DataFact]:
    if layout == "stat_highlight":  # OUT-04: the data the model named for its figures (it is built, never drawn)
        built = _stat_data(draft, data_files)
        if built is None:
            return []
        data, spec = built
        return compute_chart_facts(data, spec.aggregation) if isinstance(data, ChartData) else compute_table_facts(data)
    if result is not None:
        if layout == "chart":
            return compute_chart_facts(result.data, draft.chart.aggregation)
        return compute_table_facts(result.data)
    return []


def _fact_real_id(item: SlideOutlineItem, fact: DataFact) -> str:
    """Ids D1, D2 ... repeat on every slide, so the real id says which slide the fact belongs to: 's4-D2'."""
    return f"s{item.slide_number}-{fact.fact_id}"


def _stat_data(draft: SlideContentDraft, data_files: Sequence[DataSource]):
    """OUT-04: (built data, its spec) for the chart or table a stat_highlight slide named; None when absent or broken."""
    if draft.chart is not None:
        result = check_chart(draft.chart, data_files)
        if result.ok:
            return result.data, draft.chart
    if draft.table is not None:
        result = check_table(draft.table, data_files)
        if result.ok:
            return result.data, draft.table
    return None


def _data_origin(draft: SlideContentDraft, data_files, chart, table, layout: str, facts) -> Tuple[str, int]:
    """(source label, document_id) of the spreadsheet data that the data facts describe.

    It is the chart or table that was built (a model may fill both specs) or, for a stat slide, the data it named."""
    if chart is not None:
        return chart.source, draft.chart.document_id
    if table is not None:
        return table.source, draft.table.document_id
    if layout == "stat_highlight" and facts:
        built = _stat_data(draft, data_files)
        if built is not None:
            return built[0].source, built[1].document_id
    return "", 0


# Week 6 presentation edits (OUT-02): the name of each side of a comparison.
def _side_titles(item: SlideOutlineItem, draft: SlideContentDraft, spec, warnings: List[str]) -> Tuple[str, str]:
    titles = []
    for written, planned in ((draft.left_title, item.left_title), (draft.right_title, item.right_title)):
        title = (written or planned or "").strip()
        short = _shorten(title, spec.max_side_title_chars)
        if short != title:
            warnings.append(f'The side title "{title}" is longer than {spec.max_side_title_chars} characters and was shortened.')
        titles.append(short)
    return titles[0], titles[1]


def _shorten(text: str, limit: int) -> str:
    """Cut at a word boundary (never in the middle of a word) and mark the cut."""
    if limit <= 0 or len(text) <= limit:
        return text
    cut = text[: limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return (cut or text[: limit - 1]) + "\u2026"


# Week 6 presentation edits (OUT-04): a stat figure survives only when its number can be found in a source it cites.
def _clean_stats(
    stats: Sequence[StatItem],
    spec,
    shown: Dict[str, SourceChunk],
    facts_by_id: Dict[str, DataFact],
    valid_ids: Sequence[str],
    warnings: List[str],
) -> List[StatItem]:
    kept: List[StatItem] = []
    for stat in stats:
        value, label = stat.value.strip(), stat.label.strip()
        name = f'"{value}"' if value else "(empty)"
        ids = [a for a in dict.fromkeys(stat.source_ids) if a in valid_ids]
        numbers = _numbers(value)
        if not value or not label:
            warnings.append(f"A figure without a {'value' if not value else 'label'} was dropped.")
        elif not numbers:
            warnings.append(f"The figure {name} was dropped: a big figure must contain a number.")
        elif len(value) > spec.max_stat_value_chars:
            warnings.append(f"The figure {name} was dropped: it is longer than {spec.max_stat_value_chars} characters.")
        elif not ids:
            warnings.append(f"The figure {name} was dropped: it cites no source.")
        else:
            allowed = set()
            for alias in ids:
                allowed |= _numbers(facts_by_id[alias].text if alias in facts_by_id else shown[alias].text)
            if not numbers <= allowed:
                warnings.append(f"The figure {name} was dropped: its number is not in the source it cites.")
            else:
                note = (stat.note or "").strip() or None
                if len(label) > spec.max_stat_label_chars or (note and len(note) > spec.max_stat_note_chars):
                    warnings.append(f"The label or note of the figure {name} was shortened.")
                kept.append(
                    StatItem(
                        value=value,
                        label=_shorten(label, spec.max_stat_label_chars),
                        note=_shorten(note, spec.max_stat_note_chars) if note else None,
                        source_ids=ids,
                    )
                )
    if len(kept) > spec.max_stats:
        warnings.append(f"Only the first {spec.max_stats} of {len(kept)} figures were kept.")
    return kept[: spec.max_stats]


def _numbers(text: str) -> set:
    text = text.replace("\u066c", ",").replace("\u066b", ".")  # Arabic thousands and decimal separators
    return {round(float(found.replace(",", "")), 2) for found in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def _numbers_not_in_facts(
    bullets: Sequence[Bullet], shown: Dict[str, SourceChunk], facts_by_id: Dict[str, DataFact]
) -> List[str]:
    """Warnings for a bullet that cites a data fact but quotes a number that is in none of its cited sources."""
    found: List[str] = []
    for bullet in bullets:
        if not any(a in facts_by_id for a in bullet.source_ids):
            continue
        allowed = set()
        for alias in bullet.source_ids:
            allowed |= _numbers(facts_by_id[alias].text if alias in facts_by_id else shown[alias].text)
        extra = sorted(_numbers(bullet.text) - allowed)
        if extra:
            numbers = ", ".join(f"{number:g}" for number in extra)
            found.append(f'A bullet quotes numbers that are not in its data facts ({numbers}): "{bullet.text[:60]}"')
    return found


def _correction(invalid: List[str], valid: List[str]) -> str:
    allowed = ", ".join(valid) if valid else "none (there are no sources, so leave every source_ids list empty)"
    return (
        f"\nCORRECTION: your previous answer cited ids that do not exist ({', '.join(invalid)}). "
        f"Cite only these ids: {allowed}. Write the whole answer again."
    )
