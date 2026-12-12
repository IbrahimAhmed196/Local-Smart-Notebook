"""Grounded storytelling layer.

Turns the view-model into a narrative: chapters, "highest / lowest / spread" insights,
gaps between milestones, a proportional time ruler, a step journey and key takeaways.

Rule: NOTHING here is written by an LLM or invents a fact. Every sentence is a template
filled with values that already passed schema + source-grounding validation (ratios,
ranks, durations between validated dates). Wording is neutral ("highest", not "best"),
because higher is not always better (cost vs. speed).

Fixed wording exists in English and Arabic; the language follows `vm["lang"]`.
"""
from __future__ import annotations

from datetime import date
from typing import Any

# --------------------------------------------------------------------------- i18n
STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "chapter": "CHAPTER {n}",
        "ch_headline": "The headline numbers",
        "ch_headline_b": "The figures that frame everything that follows.",
        "ch_ranking": "How the options rank",
        "ch_ranking_b": "{m} measures across {n} options, each ranked from highest to lowest.",
        "ch_details": "The story behind each option",
        "ch_details_b": "Context for each option, straight from the source.",
        "ch_side": "Side by side",
        "ch_side_b": "{n} options on the same terms. ▲ marks the highest value in a row, ▼ the lowest.",
        "ch_side_plain": "{n} options on the same terms.",
        "ch_stack": "How they stack up",
        "ch_stack_b": "The numeric measures drawn to a shared scale.",
        "ch_steps": "Step by step",
        "ch_steps_b": "{n} steps, from start to finish.",
        "ch_unfold": "How it unfolded",
        "ch_unfold_b": "{n} milestones, in order.",
        "ch_unfold_span": "{n} milestones across {span}.",
        "ch_takeaways": "Key takeaways",
        "ch_takeaways_b": "What the data says, in short.",
        "hi_lo": "Highest: {hi} at {hv} · Lowest: {lo} at {lv}",
        "all_equal": "All options report {v}.",
        "t_ratio": "{name}: {hi} ({hv}) is {r}× {lo} ({lv}).",
        "t_range": "{name}: highest {hi} ({hv}), lowest {lo} ({lv}).",
        "t_steps": "{n} steps, from “{first}” to “{last}”.",
        "t_end": "End result: “{last}”.",
        "t_span": "{n} milestones across {span}, from {start} to {end}.",
        "t_gap": "Longest wait: {dur}, between “{a}” and “{b}”.",
        "step_start": "Start here",
        "step_end": "Final step",
        "step_n": "Step {n} of {t}",
        "gap_later": "{dur} later",
        "highs": "Highest in {n}",
        "lows": "Lowest in {n}",
        "dur_year": "{n} year", "dur_years": "{n} years",
        "dur_month": "{n} month", "dur_months": "{n} months",
        "dur_day": "{n} day", "dur_days": "{n} days",
        # interactive UI labels (toolbar + tooltips)
        "ui_focus": "Spotlight",
        "ui_all": "All",
        "ui_ranked": "Ranked",
        "ui_original": "Original order",
        "ui_extremes": "Highlight highest / lowest",
        "ui_replay": "Replay",
        "ui_reset": "Reset",
        "ui_expand": "Expand all",
        "ui_collapse": "Collapse all",
        "ui_prev": "Previous",
        "ui_next": "Next",
        "ui_play": "Play",
        "ui_pause": "Pause",
        "ui_step": "Step {i} of {n}",
        "ui_hint_charts": "Hover a bar for details, click to spotlight an option across every chart.",
        "ui_hint_cards": "Click a card to see the evidence it is based on.",
        "ui_hint_steps": "Use Play or the arrow keys to walk through the steps.",
        "ui_rank": "Rank {r} of {n}",
        "ui_of_top": "{p}% of the highest value",
        "ui_top": "Highest value",
        "ui_evidence": "Evidence from the source",
        "ui_sources": "Sources",
        "ui_page": "p. {p}",
        "ui_close": "Close",
        "sum_tldr": "The short version",
        "sum_numbers": "Numbers that matter",
        "sum_points": "Key points",
        "sum_more": "+{n} more not shown",
        "sum_glance": "At a glance",
        "sum_flow_process": "How it flows",
        "sum_flow_timeline": "When it happened",
        "sum_bottom": "The bottom line",
        "sum_highest": "Highest {name}",
        "sum_spread": "{hi} vs {lo}",
        "sum_steps": "steps from start to finish",
        "sum_milestones": "milestones",
        "sum_span": "from first to last",
        "sum_items": "covered in this brief",
        "sum_sources": "Built from {n} sources",
        "sum_more_btn": "Tap a card for the evidence",
    },
    "ar": {
        "chapter": "الفصل {n}",
        "ch_headline": "الأرقام الرئيسية",
        "ch_headline_b": "الأرقام التي تؤطّر كل ما يأتي بعدها.",
        "ch_ranking": "ترتيب الخيارات",
        "ch_ranking_b": "{m} مقاييس عبر {n} خيارات، مرتّبة من الأعلى إلى الأدنى.",
        "ch_details": "القصة وراء كل خيار",
        "ch_details_b": "سياق كل خيار كما ورد في المصدر.",
        "ch_side": "جنبًا إلى جنب",
        "ch_side_b": "{n} خيارات بالشروط نفسها. ▲ للقيمة الأعلى في الصف و▼ للأدنى.",
        "ch_side_plain": "{n} خيارات بالشروط نفسها.",
        "ch_stack": "كيف تتقارن",
        "ch_stack_b": "المقاييس الرقمية مرسومة على مقياس مشترك.",
        "ch_steps": "خطوة بخطوة",
        "ch_steps_b": "{n} خطوات من البداية إلى النهاية.",
        "ch_unfold": "كيف تطوّر الأمر",
        "ch_unfold_b": "{n} محطات بالترتيب.",
        "ch_unfold_span": "{n} محطات على مدى {span}.",
        "ch_takeaways": "أهم الخلاصات",
        "ch_takeaways_b": "ما تقوله البيانات باختصار.",
        "hi_lo": "الأعلى: {hi} بقيمة {hv} · الأدنى: {lo} بقيمة {lv}",
        "all_equal": "جميع الخيارات تسجّل {v}.",
        "t_ratio": "{name}: {hi} ({hv}) يساوي {r}× من {lo} ({lv}).",
        "t_range": "{name}: الأعلى {hi} ({hv})، والأدنى {lo} ({lv}).",
        "t_steps": "{n} خطوات، من «{first}» إلى «{last}».",
        "t_end": "النتيجة النهائية: «{last}».",
        "t_span": "{n} محطات على مدى {span}، من {start} إلى {end}.",
        "t_gap": "أطول فترة انتظار: {dur}، بين «{a}» و«{b}».",
        "step_start": "ابدأ هنا",
        "step_end": "الخطوة الأخيرة",
        "step_n": "الخطوة {n} من {t}",
        "gap_later": "بعد {dur}",
        "highs": "الأعلى في {n}",
        "lows": "الأدنى في {n}",
        "ui_focus": "تسليط الضوء",
        "ui_all": "الكل",
        "ui_ranked": "مرتّب",
        "ui_original": "الترتيب الأصلي",
        "ui_extremes": "إبراز الأعلى / الأدنى",
        "ui_replay": "إعادة التشغيل",
        "ui_reset": "إعادة ضبط",
        "ui_expand": "توسيع الكل",
        "ui_collapse": "طيّ الكل",
        "ui_prev": "السابق",
        "ui_next": "التالي",
        "ui_play": "تشغيل",
        "ui_pause": "إيقاف مؤقت",
        "ui_step": "الخطوة {i} من {n}",
        "ui_hint_charts": "مرّر على أي شريط للتفاصيل، وانقر لتسليط الضوء على خيار عبر كل الرسوم.",
        "ui_hint_cards": "انقر على البطاقة لعرض الدليل الذي تستند إليه.",
        "ui_hint_steps": "استخدم «تشغيل» أو مفاتيح الأسهم للتنقل بين الخطوات.",
        "ui_rank": "المرتبة {r} من {n}",
        "ui_of_top": "{p}% من أعلى قيمة",
        "ui_top": "أعلى قيمة",
        "ui_evidence": "الدليل من المصدر",
        "ui_sources": "المصادر",
        "ui_page": "ص. {p}",
        "ui_close": "إغلاق",
        "sum_tldr": "الخلاصة السريعة",
        "sum_numbers": "أرقام تهمّك",
        "sum_points": "النقاط الرئيسية",
        "sum_more": "+{n} أخرى غير معروضة",
        "sum_glance": "نظرة سريعة",
        "sum_flow_process": "كيف تتسلسل الخطوات",
        "sum_flow_timeline": "متى حدث ذلك",
        "sum_bottom": "المحصّلة",
        "sum_highest": "الأعلى: {name}",
        "sum_spread": "{hi} مقابل {lo}",
        "sum_steps": "خطوات من البداية إلى النهاية",
        "sum_milestones": "محطات",
        "sum_span": "من الأولى إلى الأخيرة",
        "sum_items": "يغطّيها هذا الملخص",
        "sum_sources": "مبني على {n} مصادر",
        "sum_more_btn": "انقر على البطاقة لعرض الدليل",
    },
}

# Arabic count forms: (one, two, 3-10, 11+)
_AR_UNITS = {
    "year": ("سنة", "سنتان", "سنوات", "سنة"),
    "month": ("شهر", "شهران", "أشهر", "شهرًا"),
    "day": ("يوم", "يومان", "أيام", "يومًا"),
}


def tr(lang: str, key: str, **kw: Any) -> str:
    table = STRINGS.get(lang) or STRINGS["en"]
    return (table.get(key) or STRINGS["en"][key]).format(**kw)


def ui_labels(lang: str) -> dict[str, str]:
    """All `ui_*` strings (unformatted) for the toolbar and the client script."""
    table = STRINGS.get(lang) or STRINGS["en"]
    return {k[3:]: v for k, v in table.items() if k.startswith("ui_")}


def summary_labels(lang: str) -> dict[str, str]:
    """All `sum_*` strings (unformatted) for the summary-page layout."""
    table = STRINGS.get(lang) or STRINGS["en"]
    return {k[4:]: v for k, v in table.items() if k.startswith("sum_")}


def _count(lang: str, unit: str, n: int) -> str:
    if lang == "ar":
        one, two, few, many = _AR_UNITS[unit]
        if n == 1:
            return one
        if n == 2:
            return two
        return f"{n} {few}" if 3 <= n <= 10 else f"{n} {many}"
    return tr(lang, f"dur_{unit}" if n == 1 else f"dur_{unit}s", n=n)


# --------------------------------------------------------------------------- helpers
def _trim_number(x: float) -> str:
    text = f"{x:.1f}"
    return text[:-2] if text.endswith(".0") else text


def _names(bars: list[dict[str, Any]]) -> str:
    titles = [b["title"] for b in bars]
    return titles[0] if len(titles) == 1 else (
        " & ".join(titles) if len(titles) == 2 else f"{titles[0]}, {titles[1]} +{len(titles) - 2}"
    )


def _chart_insight(chart: dict[str, Any], lang: str) -> dict[str, Any]:
    """Highest / lowest / spread for one ranked chart (bars are already sorted high->low)."""
    bars = chart["bars"]
    top_v, low_v = bars[0]["value"], bars[-1]["value"]
    if top_v == low_v:
        return {"text": tr(lang, "all_equal", v=bars[0]["display"]), "ratio": None,
                "ratio_label": None, "hi": None, "lo": None, "spread": 1.0}
    hi = [b for b in bars if b["value"] == top_v]
    lo = [b for b in bars if b["value"] == low_v]
    ratio = top_v / low_v if low_v > 0 else None
    if ratio is not None and ratio < 1.1:
        ratio = None
    return {
        "text": tr(lang, "hi_lo", hi=_names(hi), hv=hi[0]["display"], lo=_names(lo), lv=lo[0]["display"]),
        "ratio": ratio,
        "ratio_label": f"{_trim_number(ratio)}×" if ratio else None,
        "hi": {"names": _names(hi), "display": hi[0]["display"]},
        "lo": {"names": _names(lo), "display": lo[0]["display"]},
        "spread": ratio or 1.0,
    }


def _chart_takeaway(chart: dict[str, Any], lang: str) -> str:
    ins = chart["insight"]
    hi, lo = ins["hi"], ins["lo"]
    if ins["ratio"]:
        return tr(lang, "t_ratio", name=chart["name"], hi=hi["names"], hv=hi["display"],
                  r=_trim_number(ins["ratio"]), lo=lo["names"], lv=lo["display"])
    return tr(lang, "t_range", name=chart["name"], hi=hi["names"], hv=hi["display"],
              lo=lo["names"], lv=lo["display"])


def _chart_takeaways(charts: list[dict[str, Any]], lang: str, limit: int = 3) -> list[str]:
    rankable = [c for c in charts if c["insight"]["hi"]]
    top = sorted(rankable, key=lambda c: c["insight"]["spread"], reverse=True)[:limit]
    return [_chart_takeaway(c, lang) for c in top]


def _duration(lang: str, d1: date, d2: date) -> str:
    """Rounded distance between two dates: years (>=2y), else months, else days; '' if same day."""
    if d2 < d1:
        d1, d2 = d2, d1
    months = (d2.year - d1.year) * 12 + d2.month - d1.month - (1 if d2.day < d1.day else 0)
    if months >= 24:
        return _count(lang, "year", round(months / 12))
    if months >= 1:
        return _count(lang, "month", months)
    days = (d2 - d1).days
    return _count(lang, "day", days) if days >= 1 else ""


# --------------------------------------------------------------------------- main
def build_story(vm: dict[str, Any]) -> dict[str, Any]:
    lang, kind = vm["lang"], vm["kind"]
    story: dict[str, Any] = {"chapters": {}, "takeaways": [], "journey": [], "ruler": None}

    def chapter(cid: str, title: str, blurb: str = "") -> None:
        story["chapters"][cid] = {
            "eyebrow": tr(lang, "chapter", n=len(story["chapters"]) + 1),
            "title": title, "blurb": blurb,
        }

    if kind == "statistics":
        charts = vm["charts"]
        for c in charts:
            c["insight"] = _chart_insight(c, lang)
        n_items = len(vm["entries"])
        if vm["kpis"]:
            chapter("headline", tr(lang, "ch_headline"), tr(lang, "ch_headline_b"))
        if charts:
            chapter("ranking", tr(lang, "ch_ranking"), tr(lang, "ch_ranking_b", m=len(charts), n=n_items))
        if vm["tiles"]:
            chapter("details", tr(lang, "ch_details"), tr(lang, "ch_details_b"))
        story["takeaways"] = _chart_takeaways(charts, lang)

    elif kind == "comparison":
        charts = vm["comparison_charts"]
        for c in charts:
            c["insight"] = _chart_insight(c, lang)
        has_flags = any(any(row["flags"]) for row in vm["matrix"])
        chapter("side", tr(lang, "ch_side"),
                tr(lang, "ch_side_b" if has_flags else "ch_side_plain", n=len(vm["entries"])))
        if charts:
            chapter("stack", tr(lang, "ch_stack"), tr(lang, "ch_stack_b"))
        story["takeaways"] = _chart_takeaways(charts, lang)

    elif kind == "process":
        items = vm["entries"]
        total = len(items)
        for i, item in enumerate(items):
            role = "start" if i == 0 else ("end" if i == total - 1 else "middle")
            if total == 1:
                role = "start"
            item["role"] = role
            item["step_label"] = (
                tr(lang, "step_start") if role == "start" and total > 1
                else tr(lang, "step_end") if role == "end"
                else tr(lang, "step_n", n=item["number"], t=total)
            )
            story["journey"].append({"n": item["number"], "title": item["title"], "role": role})
        chapter("steps", tr(lang, "ch_steps"), tr(lang, "ch_steps_b", n=total))
        if total > 1:
            story["takeaways"] = [
                tr(lang, "t_steps", n=total, first=items[0]["title"], last=items[-1]["title"]),
                tr(lang, "t_end", last=items[-1]["title"]),
            ]

    elif kind == "timeline":
        _timeline_story(vm, story, chapter)

    if vm.get("compact"):
        story["takeaways"] = story["takeaways"][:2]
    if story["takeaways"]:
        chapter("takeaways", tr(lang, "ch_takeaways"), tr(lang, "ch_takeaways_b"))
    return story


def _timeline_story(vm: dict[str, Any], story: dict[str, Any], chapter) -> None:
    from app.infographic.formatting import format_date

    lang = vm["lang"]
    items = vm["entries"]                       # already chronological, undated last
    dated = [it for it in items if it["date"] is not None]

    prev = None
    longest: tuple[date, date, dict, dict] | None = None
    longest_days = -1
    for it in dated:
        it["gap_label"] = ""
        if prev is not None:
            dur = _duration(lang, prev["date"], it["date"])
            if dur:
                it["gap_label"] = tr(lang, "gap_later", dur=dur)
            days = (it["date"] - prev["date"]).days
            if days > longest_days:
                longest_days, longest = days, (prev["date"], it["date"], prev, it)
        prev = it
    for it in items:
        it.setdefault("gap_label", "")

    if len(dated) >= 2:
        start, end = dated[0]["date"], dated[-1]["date"]
        span = _duration(lang, start, end)
        total_days = (end - start).days
        if total_days > 0:
            marks = [{
                "n": it["number"], "title": it["title"], "date_label": it["date_label"],
                "pct": round((it["date"] - start).days / total_days * 100, 2),
            } for it in dated]
            story["ruler"] = {
                "start_label": format_date(start), "end_label": format_date(end),
                "span_label": span, "marks": marks,
            }
        chapter("unfold", tr(lang, "ch_unfold"),
                tr(lang, "ch_unfold_span", n=len(items), span=span) if span
                else tr(lang, "ch_unfold_b", n=len(items)))
        if span:
            story["takeaways"].append(tr(lang, "t_span", n=len(dated), span=span,
                                         start=format_date(start), end=format_date(end)))
        if longest and len(dated) > 2:
            dur = _duration(lang, longest[0], longest[1])
            if dur:
                story["takeaways"].append(tr(lang, "t_gap", dur=dur, a=longest[2]["title"], b=longest[3]["title"]))
    else:
        chapter("unfold", tr(lang, "ch_unfold"), tr(lang, "ch_unfold_b", n=len(items)))
