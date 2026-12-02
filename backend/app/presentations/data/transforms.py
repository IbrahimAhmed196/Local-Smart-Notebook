"""Apply spreadsheet row selections without changing the cached source frame."""

import operator
from collections.abc import Sequence

import pandas as pd

from app.presentations.schemas.slide_content import RowFilter, SortOrder

from .cleaning import _as_dates, _as_numbers, _kind, _label, _named_column_format, _parse_number
from .models import SlideDataError
from .reader import _column


_COMPARE = {
    "eq": operator.eq,
    "ne": operator.ne,
    "lt": operator.lt,
    "lte": operator.le,
    "gt": operator.gt,
    "gte": operator.ge,
}


def _sort_kind(series: pd.Series) -> str:
    return "text" if _named_column_format(str(series.name)) == "id" else _kind(series)


def _keys(series: pd.Series, kind: str) -> pd.Series:
    if kind == "number":
        return series if pd.api.types.is_numeric_dtype(series) else _as_numbers(series)
    if kind == "date":
        return _as_dates(series)
    return series.map(_label, na_action="ignore").astype("string").str.strip().str.casefold()


def _filter_value(condition: RowFilter, column: str, kind: str):
    value = condition.value
    if kind == "text":
        return _label(value).strip().casefold()
    if kind == "number":
        parsed = value if isinstance(value, int) else _parse_number(value)
        if parsed is not None:
            return parsed
    elif isinstance(value, str):
        parsed = _as_dates(pd.Series([value])).iloc[0]
        if pd.notna(parsed):
            return parsed
    raise SlideDataError(
        f"Filter value {value!r} is not a valid {kind} for column '{column}'.",
        "invalid_filter_value",
        "Use a value matching the column type in DATA FILES, such as 2024 or an ISO date (2024-01-01).",
    )


def filter_rows(frame: pd.DataFrame, filters: Sequence[RowFilter] | None) -> pd.DataFrame:
    """Keep rows matching every filter. Missing values never match a comparison."""
    if not filters:
        return frame
    keep = pd.Series(True, index=frame.index)
    for condition in filters:
        column = _column(frame, condition.column)
        series = frame[column]
        kind = _sort_kind(series)
        value = _filter_value(condition, column, kind)
        keys = _keys(series, kind)
        keep &= keys.notna() & _COMPARE[condition.operator](keys, value)
    if not keep.any():
        raise SlideDataError(
            "No rows match the spreadsheet filters.", "no_filter_matches", "Check the filter values or use fewer filters."
        )
    return frame.loc[keep]


def sort_rows(frame: pd.DataFrame, sort_by: str | None, sort_order: SortOrder | None) -> pd.DataFrame:
    """Use a numeric, chronological or text sort, keeping ties in source order."""
    if not sort_by:
        return frame
    column = _column(frame, sort_by)
    kind = _sort_kind(frame[column])
    return frame.sort_values(
        column, ascending=sort_order != "desc", kind="stable", key=lambda series: _keys(series, kind),
    )
