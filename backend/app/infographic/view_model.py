"""Turns a validated InfographicPlan into a plain dict that templates only have to DISPLAY.

All decisions (ordering, grouping, bar widths, column counts, number formatting)
are made here in Python so they can be unit-tested; templates contain layout only.
"""
import logging
import re
from collections import OrderedDict
from datetime import date
from typing import Any

from app.infographic.formatting import format_date, format_metric_value, format_refs, is_rtl
from app.infographic.schema import InfographicItem, InfographicPlan
from app.infographic.poster_icons import KIND_DEFAULT, icon_svg, pick_icon
from app.infographic.metric_normalization import best_unit, cluster_metrics, coerce_numeric, unit_key
from app.infographic.storytelling import (
    _chart_insight, _chart_takeaways, build_story, summary_labels, tr, ui_labels,
)
from app.infographic.themes import resolve_theme

KIND_LABELS = {
    "process": "Process",
    "timeline": "Timeline",
    "comparison": "Comparison",
    "statistics": "Statistics",
    "summary": "Summary",
}
FALLBACK_KIND = "statistics"        # `type` is a free string in schema.py; unknown values use this layout


def normalize_kind(raw_type: str) -> str:
    key = (raw_type or "").strip().casefold()
    return key if key in KIND_LABELS else FALLBACK_KIND


# ----------------------------------------------------------------------------
def build_view_model(plan: InfographicPlan, interactive: bool = True, compact: bool = False,
                     width: int | None = None, layout: str | None = None) -> dict[str, Any]:
    """`interactive=False` is used for PNG: same content, no controls/evidence panels/script.

    `compact=True` is a shorter, narrower layout (see story.css `.is-compact`); `width` forces the
    canvas width in CSS px (480-2400) and wins over the compact default.
    """
    base_kind = normalize_kind(plan.type)
    wanted = (layout or "auto").strip().casefold()
    kind = wanted if wanted in KIND_LABELS else base_kind        # "summary" works on any plan type
    palette = resolve_theme(plan)
    numbers = {source.id: n for n, source in enumerate(plan.sources, start=1)}
    by_id = {source.id: source for source in plan.sources}

    rtl = is_rtl(plan.title, plan.subtitle, plan.summary, *(i.title for i in plan.items))
    vm: dict[str, Any] = {
        "kind": kind,
        "base_kind": base_kind,
        "interactive": interactive,
        "compact": compact,
        "theme": {
            "name": palette.name,
            "css_vars": palette.css_vars,
            "accent": palette.accent,
            "accent_2": palette.accent_2,
            "hero_bg": palette.hero_bg,
            "bar_colors": palette.bar_colors,
        },
        # Known types get a clean label; an unknown type keeps the model's own wording as the badge.
        "kind_label": KIND_LABELS.get(kind) if kind != base_kind or wanted != "auto"
        else KIND_LABELS.get(plan.type.strip().casefold(), plan.type.strip().title()),
        "title": plan.title,
        "subtitle": plan.subtitle,
        "summary": plan.summary,
        "illustration_data_url": plan.illustration_data_url,
        "hero_symbol": {"process": "➜", "timeline": "◷", "comparison": "⇄", "statistics": "▥"}.get(kind, "✦"),
        "dir": "rtl" if rtl else "ltr",
        "lang": "ar" if rtl else "en",
        "width": 1080,
        "entries": [_make_item(i, item, numbers, by_id) for i, item in enumerate(plan.items, start=1)],
        "source_groups": _source_groups(plan),
        # A compact, source-backed fact strip creates a strong editorial infographic hierarchy.
        "highlights": [],
    }
    vm["highlights"] = _build_highlights(vm["entries"], vm["lang"])
    {
        "process": _process,
        "timeline": _timeline,
        "comparison": _comparison,
        "statistics": _statistics,
        "summary": _summary,
    }[kind](vm)
    if compact:
        vm["highlights"] = []                      # repeats what the charts/cards already show
    if width is not None:
        vm["width"] = max(480, min(2400, int(width)))
    elif compact:
        vm["width"] = _compact_width(kind, len(vm["entries"]))
    if kind != "summary":                         # the summary builder owns its own story
        vm["story"] = build_story(vm)
    vm["ui"] = ui_labels(vm["lang"])
    vm["sources"] = [
        {"n": numbers[s.id], "label": s.label, "page": s.page, "excerpt": s.excerpt}
        for s in plan.sources
    ]
    # Everything the browser script needs; embedded as JSON (autoescaped by `tojson`).
    vm["client"] = {"kind": kind, "rtl": rtl, "ui": vm["ui"], "sources": vm["sources"]}
    return vm


# ---------------------------------------------------------------------------- shared
_VISUAL_KEYWORDS = [
    (("solar", "renewable", "energy", "climate", "environment", "wind", "carbon", "nature", "green"), "☼"),
    (("ai", "artificial intelligence", "model", "computer", "data", "digital", "software", "technology", "chip"), "▦"),
    (("money", "cost", "price", "revenue", "profit", "investment", "budget", "finance", "dollar"), "$"),
    (("health", "medical", "hospital", "patient", "doctor", "disease", "medicine"), "+"),
    (("people", "team", "user", "worker", "employee", "community", "customer", "population"), "♙"),
    (("research", "study", "learn", "education", "school", "student", "training", "book"), "▤"),
    (("date", "year", "milestone", "history", "launch", "release", "event", "timeline"), "◷"),
    (("compare", "versus", "alternative", "option", "difference", "advantage", "disadvantage"), "⇄"),
    (("growth", "increase", "rise", "trend", "rate", "percent", "statistics", "result", "performance"), "↗"),
    (("build", "create", "develop", "design", "prepare", "step", "process", "install", "implement"), "⚙"),
]

def _visual_symbol(title: str, description: str = "") -> str:
    """Return a deterministic, topic-aware visual marker when AI artwork is unavailable."""
    text = f"{title} {description}".casefold()
    arabic_keywords = [
        (("طاقة", "شمس", "متجددة", "بيئة", "مناخ", "رياح", "كربون"), "☼"),
        (("ذكاء اصطناعي", "حاسوب", "كمبيوتر", "بيانات", "تقنية", "تقنيات", "رقمي"), "▦"),
        (("مال", "تكلفة", "سعر", "إيرادات", "ربح", "استثمار", "ميزانية"), "$"),
        (("صحة", "طبي", "مستشفى", "مريض", "طبيب", "دواء", "مرض"), "+"),
        (("أشخاص", "فريق", "موظف", "عميل", "مجتمع", "سكان", "عمال"), "♙"),
        (("بحث", "دراسة", "تعليم", "مدرسة", "طالب", "تدريب", "كتاب"), "▤"),
        (("تاريخ", "مرحلة", "حدث", "إطلاق", "إصدار", "زمني", "خط زمني"), "◷"),
        (("مقارنة", "بديل", "خيار", "اختلاف", "ميزة", "عيب"), "⇄"),
        (("نمو", "زيادة", "اتجاه", "نسبة", "إحصاء", "نتيجة", "أداء"), "↗"),
        (("إنشاء", "بناء", "تطوير", "تصميم", "تحضير", "خطوة", "عملية", "تنفيذ"), "⚙"),
    ]
    for keywords, symbol in arabic_keywords:
        if any(word in text for word in keywords):
            return symbol
    for keywords, symbol in _VISUAL_KEYWORDS:
        if any(word in text for word in keywords):
            return symbol
    return "✦"


def _make_metric(m: Any) -> dict[str, Any]:
    """Numbers an LLM returned as text ("22%", "$41") become real numbers so they can be charted."""
    value, unit = coerce_numeric(m.value, m.unit)
    return {"name": m.name, "unit": unit, "value": value, "display": format_metric_value(value, unit)}


def _annotate_clusters(vm: dict[str, Any]) -> None:
    """Tag every metric with a `cluster` id: metrics that measure the same thing share it."""
    flat = [m for item in vm["entries"] for m in item["metrics"]]
    for m, cid in zip(flat, cluster_metrics([(m["name"], m["unit"]) for m in flat])):
        m["cluster"] = cid


def _compact_width(kind: str, n_items: int) -> int:
    if kind == "summary":
        return 760
    if kind == "comparison":
        return max(920, min(1400, 120 + 140 + 180 * n_items))
    return 720 if kind == "timeline" else 900


def _clip(text: str, limit: int = 280) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _make_item(number: int, item: InfographicItem, numbers: dict[str, int],
               by_id: dict[str, Any] | None = None) -> dict[str, Any]:
    refs = sorted({numbers[r] for r in item.source_refs if r in numbers})
    by_id = by_id or {}
    evidence = [
        {"n": numbers[r], "label": by_id[r].label, "page": by_id[r].page, "excerpt": _clip(by_id[r].excerpt)}
        for r in sorted(item.source_refs, key=lambda r: numbers.get(r, 0)) if r in by_id and r in numbers
    ]
    return {
        "evidence": evidence,
        "number": number,
        "id": item.id,
        "title": item.title,
        "description": item.description,
        "icon_data_url": item.icon_data_url,
        "visual_symbol": _visual_symbol(item.title, item.description),
        "date": item.date,                                   # kept raw for sorting
        "date_label": format_date(item.date),
        "metrics": [_make_metric(m) for m in item.metrics],
        "refs": refs,
        "refs_label": format_refs(refs),
    }


def _source_groups(plan: InfographicPlan) -> list[dict[str, Any]]:
    """Group sources that share (label, page) so 15 sources don't become 15 footer lines."""
    groups: "OrderedDict[tuple, dict[str, Any]]" = OrderedDict()
    for n, source in enumerate(plan.sources, start=1):
        key = (source.label, source.page)
        group = groups.setdefault(key, {"label": source.label, "page": source.page, "numbers": []})
        group["numbers"].append(n)
    for group in groups.values():
        group["numbers_label"] = format_refs(group["numbers"])
    return list(groups.values())


def _rank_bars(bars: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sort high->low (ties share a rank) and flag the extremes; `orig` keeps the source order."""
    for i, b in enumerate(bars):
        b["orig"] = i
    top, low = max(b["value"] for b in bars), min(b["value"] for b in bars)
    for b in bars:
        b["rank"] = 1 + sum(1 for o in bars if o["value"] > b["value"])
        b["is_top"] = top != low and b["value"] == top
        b["is_low"] = top != low and b["value"] == low
        b["count"] = len(bars)
    return sorted(bars, key=lambda b: (b["rank"], b["orig"]))


# ---------------------------------------------------------------------------- highlights & glance
_TONES = ("blue", "sky", "orange", "teal")
_GLANCE_BAR_COLORS = ("#2563eb", "#0ea5e9", "#1e3a8a", "#10b981", "#f87171", "#8b5cf6", "#f59e0b", "#64748b")


def _build_highlights(entries: list[dict[str, Any]], lang: str) -> list[dict[str, Any]]:
    """Select up to 4 diverse, high-signal KPI cards across items with factual context."""
    flat = [(item, m) for item in entries for m in item["metrics"]]
    if not flat:
        return []
    cids = cluster_metrics([(m["name"], m["unit"]) for _, m in flat])
    grouped: "OrderedDict[int, list[tuple[dict[str, Any], dict[str, Any]]]]" = OrderedDict()
    for pair, cid in zip(flat, cids):
        grouped.setdefault(cid, []).append(pair)

    picked: list[dict[str, Any]] = []
    used_keys: set[tuple[str, str]] = set()
    highest_lbl = "الأعلى" if lang == "ar" else "Highest"
    second_lbl = "الثاني" if lang == "ar" else "2nd highest"

    # First pass: highest numeric (or first) metric from each distinct measure cluster.
    for cid, pairs in grouped.items():
        if len(picked) >= 4:
            break
        nums = [p for p in pairs if _is_number(p[1]["value"])]
        if nums:
            nums_sorted = sorted(nums, key=lambda p: float(p[1]["value"]), reverse=True)
            item, m = nums_sorted[0]
            insight = f"{highest_lbl}: {item['title']}" if len(nums_sorted) >= 2 else item["title"]
        else:
            item, m = pairs[0]
            insight = item["title"]
        key = (item["id"], m["name"])
        if key in used_keys:
            continue
        used_keys.add(key)
        idx = len(picked)
        picked.append({
            "id": item["id"],
            "title": item["title"],
            "symbol": item.get("visual_symbol", "↗"),
            "value": m["display"],
            "label": m["name"],
            "insight": insight,
            "refs_label": item["refs_label"],
            "tone": _TONES[idx % len(_TONES)],
            "icon": icon_svg(pick_icon([item["title"], m["name"]], idx)),
        })

    # Second pass: if fewer than 4 cards, add runner-up from the primary numeric cluster.
    if len(picked) < 4:
        for cid, pairs in grouped.items():
            nums = sorted((p for p in pairs if _is_number(p[1]["value"])), key=lambda p: float(p[1]["value"]), reverse=True)
            if len(nums) >= 2:
                item, m = nums[1]
                key = (item["id"], m["name"])
                if key not in used_keys:
                    used_keys.add(key)
                    idx = len(picked)
                    picked.append({
                        "id": item["id"],
                        "title": item["title"],
                        "symbol": item.get("visual_symbol", "↗"),
                        "value": m["display"],
                        "label": m["name"],
                        "insight": f"{second_lbl}: {item['title']}",
                        "refs_label": item["refs_label"],
                        "tone": _TONES[idx % len(_TONES)],
                        "icon": icon_svg(pick_icon([item["title"], m["name"]], idx)),
                    })
                    if len(picked) >= 4:
                        break

    return picked[:4]


def _build_glance_comparison(vm: dict[str, Any]) -> dict[str, Any] | None:
    """Build a compact horizontal-bar comparison table for process plans with shared numeric metrics."""
    entries = vm["entries"]
    if len(entries) < 2:
        return None
    _annotate_clusters(vm)

    groups: "OrderedDict[int, list[dict[str, Any]]]" = OrderedDict()
    for item in entries:
        seen: set[int] = set()
        for m in item["metrics"]:
            if _is_number(m["value"]) and m["cluster"] not in seen:
                seen.add(m["cluster"])
                groups.setdefault(m["cluster"], []).append({"item": item, "metric": m})

    shared = [(cid, grp) for cid, grp in groups.items() if len(grp) >= 2]
    if not shared:
        return None

    # Prefer a percentage share metric as the primary horizontal bar, else the most widely reported measure.
    def _priority(pair):
        _, grp = pair
        is_pct = 1 if any(unit_key(e["metric"]["unit"]) == "%" for e in grp) else 0
        return (is_pct, len(grp))

    shared.sort(key=_priority, reverse=True)
    primary_cid, primary_grp = shared[0]
    extra_cids = [cid for cid, _ in shared[1:3]]

    primary_name = primary_grp[0]["metric"]["name"]
    extra_headers = [groups[cid][0]["metric"]["name"] for cid in extra_cids]
    denom = _denominator(primary_grp)

    bar_palette = vm.get("theme", {}).get("bar_colors") or _GLANCE_BAR_COLORS
    rows = []
    for idx, entry in enumerate(entries):
        pm = next((m for m in entry["metrics"] if m["cluster"] == primary_cid and _is_number(m["value"])), None)
        if pm is None:
            continue
        val = float(pm["value"])
        pct = max(0.0, val) / denom * 100.0 if denom > 0 else 0.0
        if val > 0:
            pct = max(pct, 4.0)
        extras = []
        for ecid in extra_cids:
            em = next((m for m in entry["metrics"] if m["cluster"] == ecid), None)
            extras.append(em["display"] if em is not None else "—")
        rows.append({
            "id": entry["id"],
            "title": entry["title"],
            "icon": icon_svg(pick_icon([entry["title"], entry["description"]], idx)),
            "primary_value": val,
            "primary_display": pm["display"],
            "pct": round(min(pct, 100.0), 2),
            "bar_color": bar_palette[idx % len(bar_palette)],
            "extras": extras,
            "refs": entry["refs"],
            "refs_label": entry["refs_label"],
            "orig": idx,
        })

    if len(rows) < 2:
        return None
    rows.sort(key=lambda r: r["primary_value"], reverse=True)
    for idx, r in enumerate(rows):
        r["bar_color"] = bar_palette[idx % len(bar_palette)]
        r["rank"] = idx + 1
        r["count"] = len(rows)

    return {
        "title": "مقارنة سريعة" if vm["lang"] == "ar" else "COMPARISON AT A GLANCE",
        "item_header": "العنصر" if vm["lang"] == "ar" else "Item",
        "primary_name": primary_name,
        "extra_headers": extra_headers,
        "rows": rows,
    }


# ---------------------------------------------------------------------------- process
def _process(vm: dict[str, Any]) -> None:
    """Steps in the given order, laid out in rows (<=4 steps: one row; otherwise 3 per row)."""
    items = vm["entries"]
    cols = max(1, min(len(items), 3 if vm["compact"] else (4 if len(items) <= 4 else 3)))
    vm["cols"] = cols
    vm["rows"] = [items[i:i + cols] for i in range(0, len(items), cols)]
    vm["glance_comparison"] = None if vm["compact"] else _build_glance_comparison(vm)


# ---------------------------------------------------------------------------- timeline
def _timeline(vm: dict[str, Any]) -> None:
    """Chronological order; items WITHOUT a date go last and are labelled (never guessed)."""
    ordered = sorted(vm["entries"], key=lambda it: (it["date"] is None, it["date"] or date.min))
    for n, item in enumerate(ordered, start=1):
        item["number"] = n
        item["side"] = "start" if n % 2 == 1 else "end"      # alternate left/right
    vm["entries"] = ordered
    vm["width"] = 1100


# ---------------------------------------------------------------------------- comparison
def _comparison(vm: dict[str, Any]) -> None:
    """Matrix: one column per item, one row per metric name (union over all items)."""
    _annotate_clusters(vm)
    names: "OrderedDict[int, str]" = OrderedDict()
    for item in vm["entries"]:
        for metric in item["metrics"]:
            names.setdefault(metric["cluster"], metric["name"])

    rows = []
    for key, name in names.items():
        cells = []
        for item in vm["entries"]:
            match = next((m for m in item["metrics"] if m["cluster"] == key), None)
            cells.append(match["display"] if match else None)     # None -> rendered as "—"
        rows.append({"name": name, "cells": cells, "cluster": key})

    # Flag the highest / lowest numeric cell per row (only when units agree and values differ).
    for row in rows:
        key = row["cluster"]
        found = []
        for idx, item in enumerate(vm["entries"]):
            m = next((m for m in item["metrics"] if m["cluster"] == key), None)
            if m is not None and _is_number(m["value"]):
                found.append((idx, float(m["value"]), unit_key(m["unit"])))
        flags = [None] * len(vm["entries"])
        if len(found) >= 2 and len({u for _, _, u in found}) == 1:
            hi, lo = max(v for _, v, _ in found), min(v for _, v, _ in found)
            if hi != lo:
                for idx, v, _ in found:
                    flags[idx] = "high" if v == hi else ("low" if v == lo else None)
        row["flags"] = flags
    for idx, item in enumerate(vm["entries"]):
        item["highs"] = sum(1 for r in rows if r["flags"][idx] == "high")
        item["lows"] = sum(1 for r in rows if r["flags"][idx] == "low")
    vm["matrix"] = rows

    # A comparison should be readable at a glance: add mini charts for numeric metrics
    # that are shared by at least two options, while retaining the full matrix below.
    numeric_groups: "OrderedDict[int, list[dict[str, Any]]]" = OrderedDict()
    for item in vm["entries"]:
        seen: set[int] = set()
        for metric in item["metrics"]:
            if _is_number(metric["value"]) and metric["cluster"] not in seen:
                seen.add(metric["cluster"])
                numeric_groups.setdefault(metric["cluster"], []).append({"item": item, "metric": metric})
    comparison_charts = []
    for entries in numeric_groups.values():
        if len(entries) < 2:
            continue
        maximum = max(float(entry["metric"]["value"]) for entry in entries)
        unit = best_unit([e["metric"]["unit"] for e in entries])
        bars = []
        for entry in entries:
            value = float(entry["metric"]["value"])
            pct = max(0.0, value) / maximum * 100 if maximum > 0 else 0.0
            if value > 0:
                pct = max(pct, 2.0)
            bars.append({
                "id": entry["item"]["id"], "value": value, "refs": entry["item"]["refs"],
                "title": entry["item"]["title"],
                "display": format_metric_value(entry["metric"]["value"], unit) if unit else entry["metric"]["display"],
                "pct": round(min(pct, 100.0), 2),
                "icon_data_url": entry["item"].get("icon_data_url"),
                "visual_symbol": entry["item"].get("visual_symbol", "⇄"),
                "refs_label": entry["item"]["refs_label"],
            })
        comparison_charts.append({"name": entries[0]["metric"]["name"], "unit": unit, "bars": _rank_bars(bars)})
    vm["comparison_charts"] = comparison_charts
    # 112px page padding + 200px label column + 250px per compared item (capped)
    vm["width"] = min(2400, max(1200, 112 + 200 + 250 * len(vm["entries"])))


# ---------------------------------------------------------------------------- statistics
def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _chart_bars(entries: list[dict[str, Any]], denominator: float, symbol: str,
                label_with_metric: bool = False, unit: str = "") -> list[dict[str, Any]]:
    bars = []
    for e in entries:
        value = float(e["metric"]["value"])
        pct = max(0.0, value) / denominator * 100 if denominator > 0 else 0.0
        if value > 0:
            pct = max(pct, 2.0)                               # keep tiny non-zero values visible
        title = f'{e["item"]["title"]} · {e["metric"]["name"]}' if label_with_metric else e["item"]["title"]
        bars.append({
            "id": e["item"]["id"], "value": value, "refs": e["item"]["refs"],
            "title": title, "refs_label": e["item"]["refs_label"],
            "icon_data_url": e["item"].get("icon_data_url"),
            "visual_symbol": e["item"].get("visual_symbol", symbol),
            # One consistent unit per chart ("98" + "52 USD/MWh" + "$41" -> all "… USD/MWh").
            "display": format_metric_value(e["metric"]["value"], unit) if unit else e["metric"]["display"],
            "pct": round(min(pct, 100.0), 2),
        })
    return bars


def _denominator(entries: list[dict[str, Any]]) -> float:
    values = [e["metric"]["value"] for e in entries]
    # Percentages are drawn against 100 so 32% doesn't look like "full" just because it's the max.
    if any(unit_key(e["metric"]["unit"]) == "%" for e in entries) and max(values) <= 100:
        return 100.0
    return float(max(values))


def _statistics(vm: dict[str, Any]) -> None:
    """Bar charts for every measure that at least two items report as a number; tiles for the rest.

    "Same measure" = same cluster (see metric_normalization): wording and unit spelling may differ.
    If nothing is shared but several numbers use the same unit, those are charted together
    ("Values in GW"), so a data-rich page never degrades to cards only.
    """
    _annotate_clusters(vm)
    groups: "OrderedDict[int, list[dict[str, Any]]]" = OrderedDict()
    for item in vm["entries"]:
        seen: set[int] = set()
        for metric in item["metrics"]:
            if _is_number(metric["value"]) and metric["cluster"] not in seen:
                seen.add(metric["cluster"])
                groups.setdefault(metric["cluster"], []).append({"item": item, "metric": metric})

    charts, charted = [], set()
    for key, entries in groups.items():
        if len(entries) < 2:
            continue
        unit = best_unit([e["metric"]["unit"] for e in entries])
        bars = _chart_bars(entries, _denominator(entries), "↗", unit=unit)
        for e in entries:
            charted.add((e["item"]["id"], key))
        charts.append({"name": entries[0]["metric"]["name"], "unit": unit, "bars": _rank_bars(bars)})

    # Fallback: leftover numbers that share a unit are still comparable with each other.
    leftovers: "OrderedDict[str, list[dict[str, Any]]]" = OrderedDict()
    for item in vm["entries"]:
        for metric in item["metrics"]:
            if (_is_number(metric["value"]) and unit_key(metric["unit"])
                    and (item["id"], metric["cluster"]) not in charted):
                leftovers.setdefault(unit_key(metric["unit"]), []).append({"item": item, "metric": metric})
    for entries in leftovers.values():
        if len(entries) < 2:
            continue
        unit = best_unit([e["metric"]["unit"] for e in entries])
        bars = _chart_bars(entries, _denominator(entries), "↗", label_with_metric=True, unit=unit)
        for e in entries:
            charted.add((e["item"]["id"], e["metric"]["cluster"]))
        charts.append({"name": f"Values in {unit}", "unit": unit, "bars": _rank_bars(bars)})

    tiles = []
    for item in vm["entries"]:
        rest = [m for m in item["metrics"] if (item["id"], m["cluster"]) not in charted]
        if rest or item["description"]:
            tiles.append({**item, "metrics": rest})

    # KPI cards: select up to 4 diverse, highest-signal figures across items (4-tone editorial strip).
    if vm["compact"]:
        kpis = []
    else:
        raw_hl = _build_highlights(vm["entries"], vm["lang"])
        kpis = [
            {
                "id": h.get("id", ""),
                "value": h["value"],
                "label": h["label"],
                "title": h.get("insight") or h.get("title", ""),
                "symbol": h.get("symbol", "↗"),
                "tone": h.get("tone", "blue"),
                "icon": h.get("icon"),
                "refs_label": h["refs_label"],
            }
            for h in raw_hl
        ]
    vm["charts"] = charts
    vm["tiles"] = tiles
    vm["kpis"] = kpis
    # Balanced card rows (3 on top, remaining balanced below) + single unified At-a-Glance table.
    entries = vm["entries"]
    per_row = 4 if len(entries) <= 4 else 3
    vm["stat_rows"] = [entries[i:i + per_row] for i in range(0, len(entries), per_row)]
    vm["glance_comparison"] = _build_glance_comparison(vm)
    if not charts and any(_is_number(m["value"]) for i in vm["entries"] for m in i["metrics"]):
        logging.getLogger(__name__).warning(
            "Statistics plan has numeric metrics but no shared measure, so no chart can be drawn. "
            "Metric names: %s", sorted({m["name"] for i in vm["entries"] for m in i["metrics"]})[:12])


# ---------------------------------------------------------------------------- summary page
def _summary(vm: dict[str, Any]) -> None:
    """One-page poster for ANY plan type: short version, hero numbers, key points, flow, chart, bottom line.

    Everything is computed from the validated plan (ranks, ratios, counts, durations); no new facts.
    """
    lang, base, compact = vm["lang"], vm["base_kind"], vm["compact"]
    entries = vm["entries"]
    sub_story: dict[str, Any] = {"ruler": None, "journey": [], "takeaways": []}
    if base == "timeline":
        _timeline(vm)                                            # chronological order + numbering
        entries = vm["entries"]
    if base in ("timeline", "process"):                         # reuse the type's own scaffolding
        sub_story = build_story({**vm, "kind": base})
    for it in entries:
        it.setdefault("role", "middle")
        it.setdefault("step_label", "")
        it.setdefault("gap_label", "")

    _statistics(vm)                                              # numeric measures -> ranked charts
    charts = vm["charts"]
    for c in charts:
        c["insight"] = _chart_insight(c, lang)
    ranked = sorted((c for c in charts if c["insight"]["hi"]), key=lambda c: c["insight"]["spread"], reverse=True)

    t = summary_labels(lang)
    # ---- hero numbers ---------------------------------------------------
    stats: list[dict[str, Any]] = []
    if base == "timeline" and sub_story.get("ruler") and sub_story["ruler"]["span_label"]:
        stats.append({"value": sub_story["ruler"]["span_label"], "label": t["span"], "sub": ""})
    if ranked:
        top = ranked[0]["insight"]
        if top["ratio_label"]:
            stats.append({"value": top["ratio_label"], "label": ranked[0]["name"],
                          "sub": t["spread"].format(hi=top["hi"]["names"], lo=top["lo"]["names"])})
    # With a spread stat already covering the top chart, show the highest value of the OTHER charts.
    others = ranked[1:4] if stats and stats[-1]["label"] == (ranked[0]["name"] if ranked else None) else ranked[:3]
    for c in others:
        stats.append({"value": c["insight"]["hi"]["display"], "label": t["highest"].format(name=c["name"]),
                      "sub": c["insight"]["hi"]["names"]})
    n = len(entries)
    count_label = {"process": t["steps"], "timeline": t["milestones"]}.get(base, t["items"])
    stats.append({"value": str(n), "label": count_label, "sub": ""})
    if base == "process" and n > 1:                              # where it starts, where it ends
        stats.append({"value": entries[0]["title"], "label": tr(lang, "step_start"), "sub": ""})
        stats.append({"value": entries[-1]["title"], "label": tr(lang, "step_end"), "sub": ""})
    if base == "timeline":
        dated = [e for e in entries if e["date_label"]]
        if len(dated) >= 2:
            stats.append({"value": dated[0]["date_label"], "label": dated[0]["title"], "sub": ""})
            stats.append({"value": dated[-1]["date_label"], "label": dated[-1]["title"], "sub": ""})
    seen_values: set[str] = set()
    uniq = []
    for st in stats:                                             # no duplicate numbers
        if st["value"] not in seen_values:
            seen_values.add(st["value"]); uniq.append(st)
    for i, st in enumerate(uniq):
        m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*%\s*", st["value"])
        st["pct"] = min(100.0, float(m.group(1))) if m and float(m.group(1)) <= 100 else None   # -> donut ring
        st["icon"] = icon_svg(pick_icon([st["sub"], st["label"]], i + 1, KIND_DEFAULT.get(base)))
    vm["sum_stats"] = uniq[:3 if compact else 4]

    # ---- key points -----------------------------------------------------
    cap = 4 if compact else 6
    points = []
    for it in entries[:cap]:
        metric = next((m for m in it["metrics"] if _is_number(m["value"])), None) or (it["metrics"][0] if it["metrics"] else None)
        texts = [it["title"], it["description"], " ".join(m["name"] for m in it["metrics"])]
        points.append({**it, "chip": metric, "short": _clip(it["description"], 150),
                       "icon": icon_svg(pick_icon(texts, len(points)))})
    vm["sum_points"] = points
    vm["sum_more"] = max(0, n - cap)

    # ---- glance + bottom line ------------------------------------------
    vm["sum_charts"] = ranked[: (1 if compact else 2)] or charts[: (1 if compact else 2)]
    bottom = sub_story.get("takeaways") or _chart_takeaways(charts, lang, limit=3)
    vm["sum_bottom"] = bottom[: (2 if compact else 3)]
    vm["sum_t"] = t
    vm["sum_hero_icon"] = icon_svg(pick_icon([vm["title"], vm["subtitle"], vm["summary"]], 0, KIND_DEFAULT.get(base)))
    vm["sum_bottom_icon"] = icon_svg("bulb")
    vm["sum_book_icon"] = icon_svg("book")
    vm["sum_sources"] = t["sources"].format(n=len(vm["source_groups"]))
    vm["story"] = {"chapters": {}, "takeaways": [], "journey": sub_story.get("journey", []),
                   "ruler": sub_story.get("ruler")}
    vm["width"] = 940
