"""Prompt for writing the content of ONE slide (used by slide_content_agent.py).

The JSON schema is added by the Ollama client, so this text only has to explain the job.
Sources are shown to the model under short ids (S1, S2 ...) so it can cite them reliably.
"""

from typing import Dict, Optional, Sequence

from app.core.config import settings
from app.presentations.data import ColumnProfile, DataFact, SourceCatalog, limits
from app.presentations.schemas.layouts import get_layout
from app.presentations.schemas.slide_content import SourceChunk

# Week 6 presentation edits (ARC-06): the bullet counts below are {min} / {max} placeholders that are filled
# from the layout registry (presentations/schemas/layouts.py), so the prompt can never ask for a different number than the
# code enforces. Adding a layout needs a rule here too (tests/presentations/test_layouts.py checks it).
# Week 6 presentation edits (OUT-02 / OUT-03 / OUT-04): comparison, stat_highlight and conclusion. Their extra numbers
# ({min_stats}, {max_stats}, {max_next_steps}) come from the registry as well; the character limits are in the text budget.
LAYOUT_RULES: Dict[str, str] = {
    "title": (
        'Write only a one-line "subtitle" that says what the presentation is about. '
        'Leave "bullets" and "right_bullets" empty.'
    ),
    "bullet_points": 'Write {min} to {max} bullets in "bullets". Leave "right_bullets" empty.',
    "two_columns": (
        'Write {min} to {max} bullets in "bullets" (left column) and {min} to {max} in "right_bullets" (right column). '
        "The two columns should complement or contrast each other."
    ),
    "comparison": (
        'Write a comparison of two sides. "left_title" and "right_title" name the two sides in a few words, '
        'for example "Before" and "After" or "Option A" and "Option B". '
        'Write {min} to {max} bullets in "bullets" (the left side) and the same number in "right_bullets" (the right side). '
        "The bullets are aligned: the first bullet of each side covers the same aspect, then the second, and so on. "
        "Each bullet describes only its own side; do not repeat the name of the side in every bullet."
    ),
    "chart": (
        'Fill "chart" using ONLY identifiers from DATA FILES. '
        '"document_id" must match a listed spreadsheet. '
        '"sheet" must exactly match one of its sheet names. '
        '"x_column" and every entry in "y_columns" must exactly match columns from that sheet. '
        "Do not add units, rename columns, or copy column names from PDF headings. "
        'Example: if DATA FILES lists "Revenue", use "y_columns": ["Revenue"], '
        'even when the PDF calls it "Revenue (EGP)". '
        'Put units in "title", for example "Revenue by region (EGP)". '
        'For requested subsets, fill "filters" with column, operator and value for each condition. '
        'Use "eq", "ne", "lt", "lte", "gt" or "gte". Use ISO dates such as 2024-01-01. '
        "Never generate chart values; Python computes them from the spreadsheet. "
        'Write {min} to {max} supporting bullets in "bullets". Leave "right_bullets" empty.'
    ),
    "table": (
        'Populate the top-level "table" field with a non-null object; do not omit it. '
        'Include "document_id", "sheet", "columns", "max_rows", and "title" inside "table". '
        "Use ONLY identifiers from DATA FILES. "
        '"document_id" must match a listed spreadsheet. '
        '"sheet" must exactly match a sheet in that spreadsheet; use null for CSV files. '
        '"columns" must contain exact column names from that sheet, preserving spelling and punctuation. '
        "Document headings are descriptive text, not spreadsheet identifiers. "
        'Do not append units to column identifiers. Put supported units in the title inside "table". '
        'Choose "max_rows" according to the requested records and the supplied table limits. '
        'For top 5 by Revenue, use sort_by="Revenue", sort_order="desc" and max_rows=5. '
        'For requested subsets, use "filters" with column, operator and value for each condition. '
        'For only 2024, use column="Year", operator="eq", value=2024 if Year is listed. '
        'Use "eq", "ne", "lt", "lte", "gt" or "gte" and use ISO dates such as 2024-01-01. '
        'Sort and filter columns must come from the same sheet, even if omitted from "columns". '
        "Never generate cell values; Python reads them from the spreadsheet. "
        'Write {min} to {max} supporting bullets in "bullets". Leave "right_bullets" empty.'
    ),
    "stat_highlight": (
        'Write {min_stats} to {max_stats} big figures in "stats". Each figure has "value" (the number exactly as it is written '
        'in a source, with its unit or % sign), "label" (what the number measures), an optional short "note" '
        '(one line of context) and "source_ids" (the source or data fact that contains the number). '
        "Copy numbers; never calculate, round, convert or estimate one. A figure whose number is not in a source "
        "it cites is removed from the slide.{data_route} "
        'Leave "bullets" and "right_bullets" empty.'
    ),
    "conclusion": (
        'This is the last slide. Write {min} to {max} short takeaways in "bullets": the most important things '
        "the audience should remember. Do not introduce new facts and do not repeat an earlier bullet word for word. "
        'Optionally write up to {max_next_steps} concrete next steps or a call to action in "next_steps"; '
        'leave "next_steps" empty when the sources suggest none. Leave "right_bullets" empty.'
    ),
}

TEMPLATE = """You write the content of ONE slide of a presentation, using only the SOURCES below.

PRESENTATION: {presentation_title}
AUDIENCE: {audience}
STYLE: {style}
SLIDE {slide_number}: {title}
PURPOSE: {purpose}
LAYOUT: {layout}
ORIGINAL USER REQUEST:
{user_request}

LAYOUT RULES:
{layout_rules}
{text_budget}

GENERAL RULES:
- Use only facts that appear in the SOURCES. Do not invent facts, names or numbers.
- For every bullet, list in "source_ids" the ids of the sources that support it (for example ["S1"]). Use only ids shown below.
- Write in the same language as the SOURCES.
- "speaker_notes": 2 to 4 sentences the presenter can say aloud for this slide.
- Leave every field the layout does not use empty (or null).
- For chart and table specifications, copy sheet and column names EXACTLY from DATA FILES (such as csv and xlsx).
- Never use PDF table headings as spreadsheet column names.
- Never append units, explanations, or parentheses to column identifiers.
- Put units in the chart or table title instead. 
- Use the original request to recover requirements relevant to THIS slide. Do not put every requested feature on every slide.
- If the user requested a specific chart type for this slide's subject, use that chart_type exactly: bar, line, or pie.
- For a detailed-records table, preserve every explicitly requested column.
- If the user asks for complete records without naming columns, include all columns listed for the selected sheet, up to {max_table_columns} columns.
- Preserve the requested record count in table.max_rows, up to {max_table_rows} rows.
- Keep bullets and speaker notes focused on this slide's purpose.
- Do not repeat general findings on every slide.
- Every factual statement in speaker notes must be supported by SOURCES, just like the bullets.

SOURCES:
{sources}
{data_files}{data_facts}

FINAL CHECK BEFORE RETURNING JSON:
For chart or table layouts, DATA FILES is the sole authority for spreadsheet identifiers.
Check every selected column against the selected sheet's listed columns.
Copy only the column name, excluding any type annotation shown in the catalog.
If your selected name is absent, replace it with the exact listed name for the intended field.
Example: "Revenue" listed as numeric means the identifier is "Revenue", not "Revenue (number)".
Never append a currency or unit to an identifier. Units belong in the display title.
If the needed field does not exist, leave the chart or table null rather than inventing a column.
Return only the requested JSON. Do not include this checklist in the output.
{feedback}"""

NO_SOURCES = (
    "(No source text was found for this slide. Write short, cautious, general content "
    "and leave every source_ids list empty.)"
)


def render_sources(sources: Dict[str, SourceChunk]) -> str:
    if not sources:
        return NO_SOURCES
    lines = []
    for alias, chunk in sources.items():
        where = chunk.filename + (f", page {chunk.page}" if chunk.page else "")
        lines.append(f"[{alias}] ({where})\n{chunk.text.strip()}")
    return "\n\n".join(lines)


def _describe_column(name: str, kind: str, profile: Optional[ColumnProfile]) -> str:
    """'Region (text) [4 distinct, e.g. North, South]'. The name and the kind keep their old form."""
    text = f"{name} ({kind})"
    if profile is None:
        return text
    detail = f"{profile.distinct} distinct"
    if profile.examples:
        detail += ", e.g. " + ", ".join(profile.examples)
    if profile.low is not None:
        detail += f", {profile.low} to {profile.high}"
    return f"{text} [{detail}]"


# Week 6 presentation edits (DAT-05): the catalog also shows the row count, the number of distinct values, example
# labels for text columns, the range of number / date columns, and a note for everything left out by a limit.
# The same text is given to the outline step (generate_outline).
def render_data_files(catalog: Sequence[SourceCatalog]) -> str:
    if not catalog:
        return ""
    lines = [
        "",
        "DATA FILES (spreadsheets you may use; column kinds are in parentheses, details about the values are in square "
        "brackets and are not part of the column name):",
    ]
    for source in catalog:
        lines.append(f'- document_id={source.document_id}, file "{source.filename}"')
        for sheet in source.sheets:
            columns = ", ".join(_describe_column(name, kind, sheet.profiles.get(name)) for name, kind in sheet.columns)
            label = f'sheet "{sheet.name}"' if sheet.name else "(single table)"
            rows = f", {sheet.rows} rows" if sheet.rows else ""
            lines.append(f"    {label}{rows}: {columns}")
            if sheet.columns_left_out:
                lines.append(f"    ({sheet.columns_left_out} more columns of this sheet are not listed)")
        if source.sheets_left_out:
            lines.append(f"    ({source.sheets_left_out} more sheets of this file are not listed)")
    if getattr(catalog, "files_left_out", 0):
        lines.append(f"- ({catalog.files_left_out} more spreadsheets are not listed)")
    return "\n".join(lines) + "\n"


# Week 6 presentation edits (DAT-06): the facts Python computed from the finished chart / table. They are shown as
# citable sources D1, D2 ... and are the only numbers a bullet about the data may use.
def render_data_facts(facts: Sequence[DataFact], layout: str = "") -> str:
    if not facts:
        return ""
    if layout == "stat_highlight":  # OUT-04: the figures themselves come from the facts
        lines = ["", "DATA FACTS (computed by Python from the spreadsheet you named; nothing is drawn from it):"]
        lines += [f"[{fact.fact_id}] {fact.text}" for fact in facts]
        lines.append('Write the figures ("stats") and the speaker notes now; leave "chart" and "table" null.')
        lines.append(
            'Take each figure from DATA FACTS or SOURCES and copy its number exactly. '
            'Put the fact id in "source_ids", for example ["D1"].'
        )
        return "\n".join(lines) + "\n"
    lines = ["", "DATA FACTS (computed by Python from the spreadsheet; the chart or table is already built):"]
    lines += [f"[{fact.fact_id}] {fact.text}" for fact in facts]
    lines.append('Write the bullets and speaker notes now; leave "chart" and "table" null.')
    lines.append(
        'Bullets about the data may use only the numbers in DATA FACTS. Put the fact id in "source_ids", for example ["D1"].'
    )
    return "\n".join(lines) + "\n"


def _stat_data_route(catalog: Sequence[SourceCatalog]) -> str:
    """The sentence that lets a stat_highlight slide take its figures from a spreadsheet (empty when that cannot work)."""
    if not catalog or not settings.presentation_slide_data_facts:
        return ""
    return (
        ' To use figures from a spreadsheet, fill "chart" with the data to summarise (it is not drawn; '
        'Python then computes DATA FACTS from it) and leave "stats" empty until DATA FACTS are shown.'
    )


def build_slide_prompt(
    *,
    presentation_title: str,
    audience: str,
    style: Optional[str],
    user_request: str = "",
    slide_number: int,
    title: str,
    purpose: str,
    layout: str,
    sources: Dict[str, SourceChunk],
    catalog: Sequence[SourceCatalog] = (),
    facts: Sequence[DataFact] = (),
    feedback: str = "",
) -> str:
    spec = get_layout(layout)
    if spec.max_bullets:
        text_budget = (
            f"Keep each bullet to one idea, at most {spec.max_words_per_bullet} words "
            f"and {spec.max_bullet_chars} characters."
        )
    elif spec.max_stats:
        text_budget = (
            f"Keep each figure's value within {spec.max_stat_value_chars} characters, its label within "
            f"{spec.max_stat_label_chars} and its note within {spec.max_stat_note_chars}."
        )
    else:
        text_budget = f"Use at most {spec.max_subtitle_chars} characters in the subtitle."
    if spec.max_side_title_chars:
        text_budget += f" Keep each side title within {spec.max_side_title_chars} characters."
    if spec.max_next_steps:
        text_budget += " Each next step follows the same word and character limits as a takeaway."
    text_budget += f" Keep the title, subtitle and bullets within {spec.max_slide_chars} characters combined."
    chart = spec.chart_limits
    if chart:
        text_budget += (
            f" Chart limits: {chart['max_series']} series, {chart['max_bar_categories']} bar categories, "
            f"{chart['max_line_points']} line points or {chart['max_pie_slices']} pie slices."
        )
    return TEMPLATE.format(
        presentation_title=presentation_title,
        audience=audience,
        style=style or "clear and professional",
        slide_number=slide_number,
        title=title,
        purpose=purpose,
        layout=layout,
        user_request=user_request,
        layout_rules=LAYOUT_RULES[layout].format(
            min=spec.min_bullets,
            max=spec.max_bullets,
            min_stats=spec.min_stats,
            max_stats=spec.max_stats,
            max_next_steps=spec.max_next_steps,
            data_route=_stat_data_route(catalog),
        ),
        text_budget=text_budget,
        max_table_columns=limits.MAX_TABLE_COLUMNS,
        max_table_rows=limits.MAX_TABLE_ROWS,
        sources=render_sources(sources),
        data_files=render_data_files(catalog),
        data_facts=render_data_facts(facts, layout),
        feedback=feedback,
    )
