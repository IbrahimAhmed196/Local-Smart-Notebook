"""Slide content schemas (what the LLM writes + the finished, renderable slide JSON).

Kept in its own file so the outline schemas in presentations/schemas/slides.py stay untouched.
"""

import math
from typing import List, Literal, Optional, Union

from pydantic import BaseModel, Field, field_validator, model_validator

# Week 6 presentation edits (ARC-06): the layouts live in presentations/schemas/layouts.py (one registry for the
# schema, outline, prompt, agent and renderer). They are re-exported here so old imports keep working.
from app.presentations.schemas.images import ImageSpec
from app.presentations.schemas.layouts import DEFAULT_LAYOUT, SLIDE_LAYOUTS  # noqa: F401

# A 7B model often gets small things wrong (a string where a list is expected, "average" for "mean").
# These helpers fix the harmless ones so a whole slide is not thrown away because of them.
_CHART_TYPES = {
    "bar": "bar",
    "column": "bar",
    "columns": "bar",
    "bar chart": "bar",
    "histogram": "bar",
    "line": "line",
    "line chart": "line",
    "trend": "line",
    "pie": "pie",
    "pie chart": "pie",
    "donut": "pie",
    "doughnut": "pie",
}
_AGGREGATIONS = {
    "sum": "sum",
    "total": "sum",
    "add": "sum",
    "mean": "mean",
    "average": "mean",
    "avg": "mean",
    "count": "count",
    "none": "none",
    "": "sum",
}


def _as_list(value):
    if value is None:
        return []
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    return value


def _no_sheet(value):
    if isinstance(value, str) and value.strip().lower() in ("", "none", "null", "n/a", "-"):
        return None
    return value


def _blank_to_none(value):
    """A model often writes "" or "none" for a field it leaves out."""
    if value is None:
        return None
    text = str(value).strip()
    return None if text.lower() in ("", "none", "null", "n/a", "-") else text


def _as_int(value):
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value.strip())
    if isinstance(value, float) and value == int(value):
        return int(value)
    return value


class SourceChunk(BaseModel):
    """A piece of a document that is given to the LLM as evidence for ONE slide."""

    chunk_id: str = Field(..., description="Unique id of the chunk (from the retrieval side)")
    document_id: int
    filename: str
    text: str
    page: Optional[int] = None


class Citation(BaseModel):
    """Where a slide's facts come from (one of the chunks given for that slide, or one of its data facts)."""

    source_id: str
    document_id: int
    filename: str
    page: Optional[int] = None
    # Week 6 presentation edits (DAT-06): set only for a data fact (source_id such as 's4-D2'): the fact itself,
    # for example "Highest Revenue: North with 200,000". filename is then the chart's or table's source label.
    text: Optional[str] = None


class Bullet(BaseModel):
    text: str = Field(..., description="One short bullet point")
    source_ids: List[str] = Field(
        default_factory=list,
        description="Ids of the sources that support this bullet, taken only from the SOURCES list",
    )

    @field_validator("source_ids", mode="before")
    @classmethod
    def _ids_as_list(cls, value):
        return _as_list(value)


class StatItem(BaseModel):
    """One big figure of a stat_highlight slide (OUT-04).

    The model never calculates: the value is copied from a source, or from a data fact that code computed. The slide
    writer checks that every number in `value` appears in a cited source, and drops the figure when it does not."""

    value: str = Field(..., description='The figure as written in its source, with its unit or % sign: "632,000", "12.5%"')
    label: str = Field(..., description="What the figure measures, in a few words")
    note: Optional[str] = Field(None, description="Optional short line of context under the label")
    source_ids: List[str] = Field(
        default_factory=list,
        description="Ids of the sources (S1, S2 ...) or data facts (D1, D2 ...) that contain this figure",
    )

    @field_validator("value", mode="before")
    @classmethod
    def _value_as_text(cls, value):
        if isinstance(value, bool):
            raise ValueError("value must be a number written as text")
        if isinstance(value, (int, float)):
            value = f"{value:,}" if isinstance(value, int) else f"{value:g}"
        return value.strip() if isinstance(value, str) else value

    @field_validator("note", mode="before")
    @classmethod
    def _note(cls, value):
        return _blank_to_none(value)

    @field_validator("source_ids", mode="before")
    @classmethod
    def _ids_as_list(cls, value):
        return _as_list(value)


ChartType = Literal["bar", "line", "pie"]
SortOrder = Literal["asc", "desc"]
FilterOperator = Literal["eq", "ne", "lt", "lte", "gt", "gte"]
TableColumnFormat = Literal["text", "integer", "year", "id", "decimal", "currency", "percent", "date"]

_FILTER_SYMBOLS = {"=": "eq", "==": "eq", "!=": "ne", "<": "lt", "<=": "lte", ">": "gt", ">=": "gte"}


class RowFilter(BaseModel):
    column: str = Field(min_length=1, description="Column name from DATA FILES")
    operator: FilterOperator
    value: str | int | float

    @field_validator("operator", mode="before")
    @classmethod
    def _normalise_operator(cls, value):
        if isinstance(value, str):
            value = value.strip().lower()
            return _FILTER_SYMBOLS.get(value, value)
        return value

    @field_validator("value", mode="before")
    @classmethod
    def _finite_filter_value(cls, value):
        if isinstance(value, bool) or (isinstance(value, float) and not math.isfinite(value)):
            raise ValueError("Use text or a finite number for the filter value")
        return value


class ChartSpec(BaseModel):
    """The LLM only NAMES the data. The numbers are computed by code from the real file."""

    chart_type: ChartType = "bar"
    title: str = ""
    document_id: int = Field(..., description="document_id of a spreadsheet from DATA FILES")
    sheet: Optional[str] = Field(None, description="Sheet name (leave empty for a CSV file)")
    x_column: str = Field(..., description="Column used for the categories / x axis")
    y_columns: List[str] = Field(..., description="Numeric column(s) to plot")
    aggregation: Literal["sum", "mean", "count", "none"] = Field(
        "sum", description="How to combine rows that share the same x value; 'none' = use rows as they are"
    )
    filters: list[RowFilter] | None = Field(None, description="All filters must match before aggregation")

    @field_validator("chart_type", mode="before")
    @classmethod
    def _chart_type(cls, value):
        return _CHART_TYPES.get(str(value).strip().lower(), value)

    @field_validator("aggregation", mode="before")
    @classmethod
    def _aggregation(cls, value):
        return _AGGREGATIONS.get(str(value if value is not None else "").strip().lower(), value)

    @field_validator("y_columns", mode="before")
    @classmethod
    def _y_columns(cls, value):
        return _as_list(value)

    @field_validator("document_id", mode="before")
    @classmethod
    def _document_id(cls, value):
        return _as_int(value)

    @field_validator("sheet", mode="before")
    @classmethod
    def _sheet(cls, value):
        return _no_sheet(value)


class TableSpec(BaseModel):
    """The LLM only NAMES the columns. The cells are read by code from the real file."""

    title: str = ""
    document_id: int = Field(..., description="document_id of a spreadsheet from DATA FILES")
    sheet: Optional[str] = Field(None, description="Sheet name (leave empty for a CSV file)")
    columns: List[str] = Field(..., description="Columns to show, in order")
    max_rows: int = Field(8, description="How many rows to show after filtering and sorting")
    sort_by: str | None = Field(None, description="Source column to sort by, even if it is not displayed")
    sort_order: SortOrder | None = Field(None, description="Defaults to ascending when sort_by is supplied")
    filters: list[RowFilter] | None = Field(None, description="All filters must match before sorting")

    @field_validator("columns", mode="before")
    @classmethod
    def _columns(cls, value):
        return _as_list(value)

    @field_validator("document_id", "max_rows", mode="before")
    @classmethod
    def _ints(cls, value):
        return _as_int(value)

    @field_validator("sheet", mode="before")
    @classmethod
    def _sheet(cls, value):
        return _no_sheet(value)


class SlideContentDraft(BaseModel):
    """What the LLM returns for ONE slide (before the code validates it)."""

    subtitle: Optional[str] = Field(None, description="One line under the title (title layout)")
    bullets: List[Bullet] = Field(
        default_factory=list,
        description="Main bullets (left column for two_columns and comparison, the takeaways for conclusion)",
    )
    right_bullets: List[Bullet] = Field(default_factory=list, description="Right column (two_columns and comparison only)")
    speaker_notes: str = Field("", description="2-4 sentences the presenter can say for this slide")
    chart: Optional[ChartSpec] = Field(
        None, description="For the chart layout; a stat_highlight slide may name its data here (it is not drawn)"
    )
    table: Optional[TableSpec] = Field(
        None, description="For the table layout; a stat_highlight slide may name its data here (it is not drawn)"
    )
    # --- OUT-02 / OUT-03 / OUT-04 ---
    left_title: Optional[str] = Field(None, description="Title above the left side (comparison only)")
    right_title: Optional[str] = Field(None, description="Title above the right side (comparison only)")
    next_steps: List[Bullet] = Field(
        default_factory=list, description="Optional next steps or call to action (conclusion only)"
    )
    stats: List[StatItem] = Field(default_factory=list, description="The big figures (stat_highlight only)")

    @field_validator("bullets", "right_bullets", "next_steps", mode="before")
    @classmethod
    def _plain_bullets(cls, value):
        if value is None:
            return []
        if isinstance(value, str):
            value = [value]
        return [{"text": item} if isinstance(item, str) else item for item in value]

    @field_validator("stats", mode="before")
    @classmethod
    def _no_stats(cls, value):
        return [] if value in (None, "", "none", "null") else value

    @field_validator("left_title", "right_title", mode="before")
    @classmethod
    def _side_title(cls, value):
        return _blank_to_none(value)

    @field_validator("speaker_notes", mode="before")
    @classmethod
    def _notes(cls, value):
        if isinstance(value, list):
            return " ".join(str(v) for v in value)
        return "" if value is None else value

    @field_validator("chart", "table", mode="before")
    @classmethod
    def _empty_spec_is_none(cls, value):
        return None if value in ({}, [], "", "null", "none") else value


# Week 6 presentation edits (DAT-01): ChartData / TableData used to accept anything, so a bad deck
# (from the model or from PUT /deck) crashed python-pptx or drew a broken chart. They now reject it.
class SeriesData(BaseModel):
    name: str
    values: List[float]

    @field_validator("values")
    @classmethod
    def _finite(cls, values):
        if any(not math.isfinite(v) for v in values):
            raise ValueError("values must be real numbers (no NaN or infinity)")
        return values


class ChartData(BaseModel):
    """A chart with its numbers already computed, ready for the renderer."""

    chart_type: ChartType
    title: str
    categories: List[str]
    series: List[SeriesData]
    source: str = Field(..., description="Which file / sheet the numbers came from")

    @model_validator(mode="after")
    def _consistent(self):
        if not self.categories or any(not c.strip() for c in self.categories):
            raise ValueError("a chart needs at least one category and no empty category names")
        if not self.series:
            raise ValueError("a chart needs at least one series")
        names = [s.name.strip().casefold() for s in self.series]
        if len(set(names)) != len(names):
            raise ValueError("series names must be different from each other")
        for s in self.series:
            if len(s.values) != len(self.categories):
                raise ValueError(
                    f"series '{s.name}' has {len(s.values)} values but the chart has {len(self.categories)} categories"
                )
        return self


class TableData(BaseModel):
    """A table with its cells already read from the file, ready for the renderer."""

    title: str
    columns: List[str]
    rows: List[List[Union[str, int, float, None]]]
    source: str
    column_formats: list[TableColumnFormat] | None = None

    @model_validator(mode="after")
    def _consistent(self):
        if not self.columns or any(not c.strip() for c in self.columns):
            raise ValueError("a table needs at least one column and no empty column names")
        if self.column_formats is not None and len(self.column_formats) != len(self.columns):
            raise ValueError("column_formats must contain one format for each table column")
        for number, row in enumerate(self.rows, start=1):
            if len(row) != len(self.columns):
                raise ValueError(f"row {number} has {len(row)} cells but the table has {len(self.columns)} columns")
            if any(isinstance(cell, float) and not math.isfinite(cell) for cell in row):
                raise ValueError(f"row {number} contains NaN or infinity")
        return self


class SlideContent(BaseModel):
    """One finished slide: everything the renderer needs, nothing left to compute."""

    slide_number: int
    title: str
    layout_type: str
    subtitle: Optional[str] = None
    bullets: List[Bullet] = Field(default_factory=list)
    right_bullets: List[Bullet] = Field(default_factory=list)
    speaker_notes: str = ""
    chart: Optional[ChartData] = None
    table: Optional[TableData] = None
    # OUT-02 / OUT-03 / OUT-04: all optional, so a deck stored before them still loads.
    left_title: Optional[str] = None  # comparison: title of the left side (bullets)
    right_title: Optional[str] = None  # comparison: title of the right side (right_bullets)
    next_steps: List[Bullet] = Field(default_factory=list)  # conclusion: the bullets are the takeaways
    stats: List[StatItem] = Field(default_factory=list)  # stat_highlight: 1 to 4 figures
    # IMG-01: the picture on this slide (a deck stored before images existed has none). Which layouts can draw it, and
    # where, is decided by the layout registry; the renderer ignores it, with a warning, on any other layout.
    image: Optional[ImageSpec] = None
    citations: List[Citation] = Field(default_factory=list)
    is_placeholder: bool = False
    warnings: List[str] = Field(default_factory=list, description="Anything the code had to fix or drop")


class PresentationContent(BaseModel):
    """The complete deck JSON (written by the slide writer, drawn by presentations/pptx)."""

    presentation_title: str
    target_audience: str
    slides: List[SlideContent]
    warnings: List[str] = Field(default_factory=list, description="Repairs applied to the deck outline")
