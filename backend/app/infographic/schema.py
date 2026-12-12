from datetime import date as Date, datetime as DateTime
import re
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_MONTH_MAP = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}


def coerce_item_date(value) -> Date | None:
    """Normalize year-only ('2026'), year-month ('2026-03'), month-year, and ISO strings to date."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, DateTime):
        return value.date()
    if isinstance(value, Date):
        return value
    if isinstance(value, int) and 1 <= value <= 9999:
        return Date(value, 1, 1)
    if not isinstance(value, str):
        return value
    s = value.strip()
    if not s:
        return None
    # Exact YYYY-MM-DD (or ISO datetime prefix YYYY-MM-DDT...)
    m = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?:[T\s].*)?$", s)
    if m:
        return Date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    # YYYY-MM or YYYY/MM
    m = re.fullmatch(r"(\d{4})[-/](\d{1,2})", s)
    if m:
        return Date(int(m.group(1)), int(m.group(2)), 1)
    # Year only: '2026' or '2020s'
    m = re.fullmatch(r"(\d{4})s?", s)
    if m:
        return Date(int(m.group(1)), 1, 1)
    # Quarter + year: 'Q2 2026' or '2026 Q2'
    m = re.fullmatch(r"Q([1-4])\s*[-/]?\s*(\d{4})", s, re.IGNORECASE)
    if m:
        return Date(int(m.group(2)), (int(m.group(1)) - 1) * 3 + 1, 1)
    m = re.fullmatch(r"(\d{4})\s*[-/]?\s*Q([1-4])", s, re.IGNORECASE)
    if m:
        return Date(int(m.group(1)), (int(m.group(2)) - 1) * 3 + 1, 1)
    # 'March 15, 2026' or 'March 2026'
    m = re.fullmatch(r"([A-Za-z]+)\.?\s+(?:(\d{1,2}),?\s+)?(\d{4})", s)
    if m and m.group(1).casefold() in _MONTH_MAP:
        return Date(int(m.group(3)), _MONTH_MAP[m.group(1).casefold()], int(m.group(2) or 1))
    # '15 March 2026'
    m = re.fullmatch(r"(\d{1,2})\s+([A-Za-z]+)\.?,?\s+(\d{4})", s)
    if m and m.group(2).casefold() in _MONTH_MAP:
        return Date(int(m.group(3)), _MONTH_MAP[m.group(2).casefold()], int(m.group(1)))
    return value


class StrictModel(BaseModel):
    model_config=ConfigDict(extra="forbid", str_strip_whitespace=True)

class Metric(StrictModel):
    name: str = Field(min_length=1, max_length=80)
    value: bool | int | float | str | None
    unit: str | None = Field(default=None, max_length=30)

class InfographicItem(StrictModel):
    id: str = Field(pattern=r"^[A-Za-z0-9_-]+$")
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=500)
    date: Date | None = None
    metrics: list[Metric] = Field(default_factory=list, max_length=6)
    source_refs: list[str] = Field(min_length=1, max_length=6)
    icon_data_url: str | None = Field(default=None, max_length=1_500_000)

    @field_validator("date", mode="before")
    @classmethod
    def normalize_date(cls, value):
        return coerce_item_date(value)

    @field_validator("source_refs")
    @classmethod
    def unique_refs(cls, values):
        if len(values)!=len(set(values)): raise ValueError("source_refs must be unique")
        if any(not re.fullmatch(r"src_[A-Za-z0-9_-]+",v) for v in values): raise ValueError("Invalid source reference format")
        return values

class SourceReference(StrictModel):
    id: str = Field(pattern=r"^src_[A-Za-z0-9_-]+$")
    label: str = Field(min_length=1, max_length=160)
    page: int | None = Field(default=None, ge=1)
    excerpt: str = Field(min_length=1, max_length=1200)

class InfographicPlan(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    title: str = Field(min_length=1, max_length=120)
    subtitle: str = Field(default="", max_length=240)
    type: Literal["process", "timeline", "comparison", "statistics"] = "statistics"
    summary: str = Field(min_length=1, max_length=700)
    items: list[InfographicItem] = Field(min_length=1, max_length=8)
    sources: list[SourceReference] = Field(min_length=1, max_length=30)
    illustration_data_url: str | None = Field(default=None, max_length=5_000_000)
    theme: str | None = Field(default=None, max_length=40)
    @model_validator(mode="after")
    def refs_exist(self):
        ids={s.id for s in self.sources}
        if len(ids)!=len(self.sources): raise ValueError("Source IDs must be unique")
        for item in self.items:
            missing=set(item.source_refs)-ids
            if missing: raise ValueError(f"Item {item.id} references unknown sources: {sorted(missing)}")
        return self
