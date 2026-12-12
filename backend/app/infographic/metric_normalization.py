"""Make LLM-written metrics chartable.

A bar chart needs the SAME measure across several items. Local models routinely
(1) return numbers as text ("22%", "$41", "310 GW"), and
(2) word the same measure differently per item ("Cost" / "Average cost", "USD/MWh" / "USD per MWh").
Exact matching then finds no shared measure and the page degrades to cards only.

Everything here is conservative and display-only: values are never rounded or invented, and
two metrics are merged only when their (normalized) units agree AND their names overlap.
"""
from __future__ import annotations

import re

_PREFIX_UNITS = {"$": "$", "€": "€", "£": "£"}
_NUM_TEXT = re.compile(
    r"^\s*(?P<pre>[$€£])?\s*(?P<num>[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)\s*"
    r"(?P<suf>%|[A-Za-z][A-Za-z0-9/ ._·-]{0,24})?\s*$"
)


def coerce_numeric(value, unit):
    """"22%" -> (22, "%"), "$41" -> (41, "$"), "310 GW" -> (310, "GW"). Anything else is untouched."""
    if not isinstance(value, str):
        return value, unit
    m = _NUM_TEXT.match(value)
    if not m:
        return value, unit
    pre, suf = m.group("pre"), (m.group("suf") or "").strip()
    number = float(m.group("num").replace(",", ""))
    number = int(number) if number.is_integer() else number
    # A bare year-like token ("2025") is a label, not a quantity.
    if not pre and not suf and not unit and isinstance(number, int) and 1000 <= number <= 2100:
        return value, unit
    found = _PREFIX_UNITS.get(pre or "") or suf or None
    return number, (unit or found)


# --------------------------------------------------------------------------- units
_UNIT_SYNONYMS = {
    "percent": "%", "percentage": "%", "pct": "%", "perc": "%",
    "dollar": "usd", "$": "usd", "us$": "usd", "usd": "usd",
    "euro": "eur", "€": "eur", "pound": "gbp", "£": "gbp",
}


def unit_key(unit: str | None) -> str:
    """'USD per MWh' == 'usd/mwh' == '$ / MWh';  'minutes' == 'minute';  'percent' == '%'."""
    u = (unit or "").strip().casefold()
    if not u:
        return ""
    u = re.sub(r"\s+per\s+", "/", u)
    u = re.sub(r"\s*/\s*", "/", u)
    u = re.sub(r"[\s.·]", "", u)
    parts = []
    for p in u.split("/"):
        if p in _UNIT_SYNONYMS:
            parts.append(_UNIT_SYNONYMS[p])
        else:
            parts.append(p[:-1] if len(p) > 3 and p.endswith("s") and not p.endswith("ss") else p)
    return "/".join(parts)


# --------------------------------------------------------------------------- names
_STOP = {"of", "the", "a", "an", "in", "for", "per", "and", "to", "by", "on", "at",
         "average", "avg", "mean", "total", "overall"}


def _tokens(name: str) -> frozenset[str]:
    out = set()
    for tok in re.findall(r"[^\W_]+", (name or "").casefold()):
        if tok in _STOP:
            continue
        out.add(tok[:-1] if len(tok) > 3 and tok.endswith("s") and not tok.endswith("ss") else tok)
    return frozenset(out)


def _similar(a: frozenset[str], b: frozenset[str]) -> bool:
    if not a or not b:
        return False
    if a == b or a <= b or b <= a:
        return True
    return len(a & b) / len(a | b) >= 0.5


def _base(uk: str) -> str:
    return uk.split("/")[0]


def cluster_metrics(metrics: list[tuple[str, str | None]]) -> list[int]:
    """Return a cluster id per (name, unit); equal ids mean 'the same measure'.

    Units are compatible when equal, when one side is missing (unknown, not conflicting), or when
    they share the base unit ("$" vs "USD/MWh"). Names must be equal or overlap (see `_similar`).
    """
    clusters: list[list[tuple[str, frozenset[str], str]]] = []
    ids: list[int] = []
    for name, unit in metrics:
        raw, toks, uk = (name or "").strip().casefold(), _tokens(name), unit_key(unit)
        for cid, members in enumerate(clusters):
            bases = {_base(m[2]) for m in members if m[2]}
            unit_ok = not uk or not bases or _base(uk) in bases
            if unit_ok and any(raw == m[0] or _similar(toks, m[1]) for m in members):
                members.append((raw, toks, uk))
                ids.append(cid)
                break
        else:
            clusters.append([(raw, toks, uk)])
            ids.append(len(clusters) - 1)
    return ids


def best_unit(units: list[str | None]) -> str:
    """The most specific unit spelling in a cluster ("USD/MWh" beats "$" beats None)."""
    given = [u.strip() for u in units if u and u.strip()]
    return max(given, key=lambda u: len(unit_key(u))) if given else ""
