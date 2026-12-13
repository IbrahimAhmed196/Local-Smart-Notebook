"""Build an outline prompt from the extracted context and the spreadsheet catalog."""

from collections.abc import Sequence

from app.presentations.context.schemas import PresentationContext
from app.presentations.data import SourceCatalog
from app.presentations.prompts.slide_content import render_data_files
from app.presentations.schemas.layouts import DATA_LAYOUTS, SLIDE_LAYOUTS, get_layout
from app.core.config import settings


LAYOUT_NOTES = {
    "comparison": (
        'Use "comparison" for two sides of the same issue. Name the sides in left_title and right_title.'
    ),
    "chart": (
        'Use "chart" for a trend, category comparison, or share of a total. In data_hint set kind to "chart" and fill '
        "document_id, sheet, chart_type (bar, line, or pie), x (category or date column), y (value columns), and "
        "aggregation (sum, mean, count, or none). Use numeric value columns unless aggregation is count."
    ),
    "table": (
        'Use "table" when readers need to see individual records. In data_hint set kind to "table" and fill '
        "document_id, sheet, columns in display order, and rows when a row count is requested."
    ),
    "stat_highlight": (
        'Use "stat_highlight" for 1 to 4 key figures supported by facts or derived from a cataloged spreadsheet. '
        "Name the figures in the purpose."
    ),
    "conclusion": 'Use "conclusion" once, as the final slide. Wrap up the main takeaways.',
}

MAX_IMAGE_SLIDES = int(getattr(settings, "image_max_per_deck", 8))
IMAGE_RULE = (
    '- Pictures: give image_intent to at most {max_images} slides that gain from an illustration, using only these '
    'layouts: {layouts}. For those slides set image_intent.mode to "generate" and image_intent.prompt to ONE short '
    "sentence describing a concrete scene, object or place, in English. Leave image_intent null on all other slides."
)

OUTLINE_PROMPT = """Plan a presentation for this request.

TOPIC: {topic}
NUMBER OF SLIDES: {count}
AUDIENCE: {audience}
STYLE: {style}

RULES:
- Number slides consecutively from 1. Start with layout_type "title" and order the main points logically.
  The count excludes the separately rendered Sources slide. Do not include it in the outline.
- Use these layout_type values: {layouts}. Keep the deck title within {deck_title_chars} characters and other titles
  within {slide_title_chars}.
- Give each slide a distinct one-sentence purpose. Preserve explicit requests such as chart type, table columns,
  row count, filters, and sorting in the relevant purpose.
- Draw on relevant material across the supplied documents. Fill key_points with short planned points and source_hints
  with exact fact, document, or page IDs shown in the overview. Leave source_hints empty when no document supports the slide.
  Use the main language of the sources, or the language of the request if there are no text sources.
{data_rule}{image_rule}
LAYOUT GUIDANCE:
{layout_notes}

CONTEXT OVERVIEW:
{overview}
{data_files}"""

DATA_RULE = (
    "- Use only the listed DATA FILES to plan spreadsheet visuals. Copy the document_id, sheet and column names "
    "exactly, using one sheet per visual. Use null for a CSV sheet. Name the planned columns and any aggregation "
    "in the purpose. Leave data_hint null on text-only slides. Python computes the values."
)


def render_context_overview(context: PresentationContext) -> str:
    """Group verified facts with their document summaries and usable source IDs."""
    blocks = []
    for document in context.documents:
        if document.status != "used" or not (document.summary or document.facts):
            continue
        doc_id = f"doc{document.document_id}"
        lines = [f'[{doc_id}] "{document.filename}"']
        if document.summary:
            lines.append(f"  Summary: {document.summary}")
        for fact in document.facts:
            page = f" [{doc_id}:p{fact.page}]" if fact.page is not None else ""
            section = f" ({fact.section})" if fact.section else ""
            lines.append(f"  [{fact.fact_id}]{page}{section} {fact.text}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) or "(No document summaries or facts are available.)"


def build_outline_prompt(
    options: dict,
    count: str,
    context: PresentationContext,
    data_catalog: Sequence[SourceCatalog],
) -> str:
    layouts = [layout for layout in SLIDE_LAYOUTS if data_catalog or layout not in DATA_LAYOUTS]
    image_layouts = [layout for layout in layouts if get_layout(layout).supports_image]
    image_rule = ""
    if options.get("image_mode") == "generate" and image_layouts:  # IMG-03: pictures are asked for only when wanted
        image_rule = "\n" + IMAGE_RULE.format(max_images=MAX_IMAGE_SLIDES, layouts=", ".join(image_layouts))
    return OUTLINE_PROMPT.format(
        topic=options["topic"],
        count=count,
        audience=options["audience"],
        style=options["style"],
        layouts=", ".join(layouts),
        deck_title_chars=get_layout("title").max_title_chars,
        slide_title_chars=get_layout("bullet_points").max_title_chars,
        data_rule=DATA_RULE if data_catalog else "- There are no usable spreadsheets. Leave data_hint null.",
        image_rule=image_rule,
        layout_notes="\n".join(f"- {LAYOUT_NOTES[layout]}" for layout in layouts if layout in LAYOUT_NOTES),
        overview=render_context_overview(context),
        data_files=render_data_files(data_catalog),
    )
