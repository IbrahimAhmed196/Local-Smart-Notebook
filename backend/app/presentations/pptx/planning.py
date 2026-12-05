from dataclasses import dataclass, field

from app.presentations.schemas.layouts import DEFAULT_LAYOUT, find_layout
from app.presentations.schemas.slide_content import PresentationContent, SlideContent

from .constants import LABELS, MAX_TABLE_ROWS_PER_SLIDE
from .sources import _footer_text, _sources_lines


@dataclass
class Planned:
    """One slide as it will be drawn: the content, the layout actually used, the footer."""

    slide: SlideContent
    kind: str  # a layout name (title, bullet_points, two_columns, comparison, chart, table, stat_highlight, conclusion) | sources
    footer: str = ""
    lang: str = "en"  # the few words a layout adds itself ("Next steps", "VS") come from LABELS[lang]
    # REN-05 / IMG-02: what the renderer had to do to make the slide work (text too long for its box, a missing image).
    warnings: list[str] = field(default_factory=list)
    image: object | None = None  # IMG-02: the slide's picture once it has been loaded (pptx/images.py LoadedImage)

    def warn(self, message: str) -> None:
        if message not in self.warnings:
            self.warnings.append(message)


def _filled(value) -> bool:
    """A required field counts as missing when it is None, an empty list or a blank string."""
    return bool(value.strip()) if isinstance(value, str) else bool(value)


def _layout_of(slide: SlideContent) -> str:
    spec = find_layout(slide.layout_type)
    if spec is None:
        return DEFAULT_LAYOUT  # the contract: an unknown layout is a bullet slide
    if not all(_filled(getattr(slide, field)) for field in spec.required):
        return spec.fallback  # e.g. a chart slide without its chart data, a comparison without its side titles
    return spec.name


def plan_slides(deck: PresentationContent, include_sources_slide: bool = True, lang: str = "en") -> list[Planned]:
    """Decide the slides to draw: make sure there is a title slide, split long tables, and add a Sources slide at the end.

    REN-03: the conclusion look is no longer guessed from the position of the last bullet slide; a slide has it only when
    its layout is 'conclusion' (OUT-03)."""
    slides = sorted(deck.slides, key=lambda s: s.slide_number)
    if not slides or _layout_of(slides[0]) != "title":
        slides.insert(
            0,
            SlideContent(
                slide_number=0,
                title=deck.presentation_title,
                layout_type="title",
                subtitle=f"{LABELS[lang]['audience']} {deck.target_audience}",
            ),
        )

    planned: list[Planned] = []
    for s in slides:
        layout = _layout_of(s)
        if layout == "table" and len(s.table.rows) > MAX_TABLE_ROWS_PER_SLIDE:
            rows = s.table.rows
            for i in range(0, len(rows), MAX_TABLE_ROWS_PER_SLIDE):
                part = s.table.model_copy(update={"rows": rows[i : i + MAX_TABLE_ROWS_PER_SLIDE]})
                title = s.title if i == 0 else f"{s.title} {LABELS[lang]['cont']}"
                piece = s.model_copy(
                    update={
                        "table": part,
                        "title": title,
                        "bullets": s.bullets if i == 0 else [],
                        "speaker_notes": s.speaker_notes if i == 0 else "",
                    }
                )
                planned.append(Planned(piece, "table", _footer_text(piece, lang), lang))
        else:
            planned.append(Planned(s, layout, _footer_text(s, lang), lang))

    lines = _sources_lines(slides, lang)
    for slide in slides:
        for data in (slide.chart, slide.table):
            if data is not None and data.source:
                source = data.source.strip()
                if source and source not in lines:
                    lines.append(source)
    if include_sources_slide and lines:
        sources = SlideContent(
            slide_number=999,
            title=LABELS[lang]["sources"],
            layout_type="bullet_points",
            bullets=[{"text": line, "source_ids": []} for line in lines],
        )
        planned.append(Planned(sources, "sources", lang=lang))
    return planned
