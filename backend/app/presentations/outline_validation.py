"""Check an outline against the evidence and layouts it was offered."""

from collections.abc import Sequence

from app.presentations.context.schemas import PresentationContext
from app.presentations.data import SourceCatalog
from app.presentations.schemas.layouts import DATA_LAYOUTS, find_layout
from app.presentations.schemas.outline import PresentationOutlineResponse, SlideOutlineItem


def outline_key(text: str) -> str:
    return " ".join(text.strip().casefold().rstrip(".:").split())


def is_sources_slide(item: SlideOutlineItem) -> bool:
    return outline_key(item.title) in {"sources", "references", "bibliography", "المصادر", "المراجع"}


def source_hint_ids(context: PresentationContext) -> set[str]:
    allowed = set()
    for document in context.documents:
        if document.status != "used" or not (document.summary or document.facts):
            continue
        prefix = f"doc{document.document_id}"
        allowed.add(prefix)
        for fact in document.facts:
            allowed.add(fact.fact_id.casefold())
            if fact.page is not None:
                allowed.add(f"{prefix}:p{fact.page}")
    return allowed


def data_hint_issue(item: SlideOutlineItem, catalog: Sequence[SourceCatalog] | None) -> str | None:
    hint = item.data_hint
    if hint is None:
        return None
    if item.layout_type != hint.kind and item.layout_type != "stat_highlight":
        return f"the {hint.kind} data_hint does not belong on a {item.layout_type} slide"
    if catalog is None:
        return None
    source = next((source for source in catalog if source.document_id == hint.document_id), None)
    if source is None:
        return f"data_hint document_id {hint.document_id!r} is not listed in DATA FILES"
    sheet = next((sheet for sheet in source.sheets if sheet.name == hint.sheet), None)
    if sheet is None:
        sheets = ", ".join(repr(entry.name) for entry in source.sheets)
        return f"data_hint sheet {hint.sheet!r} is not listed for {source.filename} (available: {sheets})"
    columns = [name for name, _ in sheet.columns]
    named = [hint.x, *hint.y, *hint.columns]
    unknown = list(dict.fromkeys(name for name in named if name is not None and name not in columns))
    if unknown:
        return f"data_hint columns {', '.join(unknown)} are not listed for {source.filename} / {sheet.name} (available: {', '.join(columns)})"
    return None


def validate_outline(
    outline: PresentationOutlineResponse,
    bounds: tuple[int, int],
    *,
    has_data: bool,
    data_catalog: Sequence[SourceCatalog] | None,
    allowed_hints: set[str] | None,
) -> list[str]:
    slides = sorted(outline.slides, key=lambda item: item.slide_number)
    minimum, maximum = bounds
    issues = []
    if not minimum <= len(slides) <= maximum:
        expected = str(minimum) if minimum == maximum else f"{minimum} to {maximum}"
        issues.append(f"Expected {expected} outline slides, received {len(slides)}.")
    if not slides or slides[0].layout_type != "title":
        issues.append('The first slide must use the "title" layout.')
    if [item.slide_number for item in slides] != list(range(1, len(slides) + 1)):
        issues.append("Number the outline slides consecutively from 1.")
    if [i for i, item in enumerate(slides) if item.layout_type == "conclusion"] != [len(slides) - 1]:
        issues.append('Use exactly one "conclusion" slide at the end.')
    seen_titles, seen_purposes = set(), set()
    for i, item in enumerate(slides):
        label = f"Slide {item.slide_number}"
        title, purpose = outline_key(item.title), outline_key(item.purpose)
        if is_sources_slide(item):
            issues.append(f"{label} is a Sources slide. The renderer handles Sources separately.")
        if not title or title in seen_titles:
            issues.append(f"{label} has an empty or duplicate title ({item.title!r}).")
        if not purpose or purpose in seen_purposes:
            issues.append(f"{label} has an empty or duplicate purpose ({item.purpose!r}).")
        seen_titles.add(title)
        seen_purposes.add(purpose)
        if find_layout(item.layout_type, selectable_only=True) is None or (i and item.layout_type == "title"):
            issues.append(f"{label} has an invalid layout ({item.layout_type!r}).")
        if item.layout_type in DATA_LAYOUTS and not has_data:
            issues.append(f"{label} uses {item.layout_type} without a usable spreadsheet.")
        elif issue := data_hint_issue(item, data_catalog):
            issues.append(f"{label}: {issue}.")
        if allowed_hints is not None:
            invalid = [hint for hint in item.source_hints if hint.strip().casefold() not in allowed_hints]
            if invalid:
                issues.append(f"{label} has unknown source_hints: {', '.join(invalid)}.")
    return issues
