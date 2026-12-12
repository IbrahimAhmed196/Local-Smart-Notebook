"""Tests for the grounded storytelling layer and the interactive HTML output."""
import json
from datetime import date
from pathlib import Path

from app.infographic.rendering import render_html
from app.infographic.schema import InfographicPlan
from app.infographic.storytelling import _duration, tr
from app.infographic.view_model import build_view_model

SAMPLES = Path(__file__).parents[1] / "samples"


def _plan(name: str) -> InfographicPlan:
    return InfographicPlan.model_validate(json.loads((SAMPLES / f"{name}.json").read_text(encoding="utf-8")))


# ---------------------------------------------------------------- static vs interactive
def test_png_path_is_static_and_html_is_interactive():
    plan = _plan("statistics")
    static, live = render_html(plan, interactive=False), render_html(plan, interactive=True)
    assert "<script" not in static and "plan-data" not in static and "toolbar" not in static.split("</style>")[1]
    assert 'id="plan-data"' in live and "data-action=\"sort\"" in live and "focus-bar" in live
    # The story itself (chapters, insights, takeaways) is in BOTH, so PNGs get it too.
    for html in (static, live):
        assert "chapter-title" in html and "chart-insight" in html and "takeaway-list" in html


def test_every_sample_renders_both_modes():
    for path in SAMPLES.glob("*.json"):
        plan = _plan(path.stem)
        assert render_html(plan, False) and render_html(plan, True)


# ---------------------------------------------------------------- statistics
def test_statistics_bars_are_ranked_and_insights_are_computed_from_data():
    vm = build_view_model(_plan("statistics"))
    for chart in vm["charts"]:
        values = [b["value"] for b in chart["bars"]]
        assert values == sorted(values, reverse=True)
        assert [b["rank"] for b in chart["bars"]][0] == 1
    people = next(c for c in vm["charts"] if c["name"] == "Number of people")
    assert people["insight"]["ratio_label"] == "5.3×"                  # 320 / 60
    cost = next(c for c in vm["charts"] if c["name"] == "Monthly cost")
    assert cost["insight"]["ratio"] is None                            # lowest is $0: no division
    assert "Car" in cost["insight"]["text"] and "$190" in cost["insight"]["text"]
    assert len(vm["story"]["takeaways"]) <= 3


def test_statistics_does_not_repeat_kpis_in_a_second_strip():
    html = render_html(_plan("statistics"), False)
    assert '<section class="kpi-strip"' in html and '<section class="highlight-strip"' not in html


# ---------------------------------------------------------------- timeline
def test_duration_units():
    assert _duration("en", date(1950, 1, 1), date(1956, 1, 1)) == "6 years"
    assert _duration("en", date(2020, 1, 1), date(2020, 4, 1)) == "3 months"
    assert _duration("en", date(2020, 1, 1), date(2020, 1, 9)) == "8 days"
    assert _duration("en", date(2020, 1, 1), date(2020, 1, 1)) == ""
    assert _duration("ar", date(2020, 1, 1), date(2022, 1, 1)) == "سنتان"


def test_timeline_gaps_and_ruler():
    vm = build_view_model(_plan("timeline"))
    assert vm["entries"][0]["gap_label"] == ""
    assert vm["entries"][1]["gap_label"] == "6 years later"            # 1950 -> 1956
    ruler = vm["story"]["ruler"]
    pcts = [m["pct"] for m in ruler["marks"]]
    assert pcts[0] == 0 and pcts[-1] == 100 and pcts == sorted(pcts)
    assert any("Longest wait: 41 years" in t for t in vm["story"]["takeaways"])


# ---------------------------------------------------------------- process / comparison
def test_process_roles_and_journey():
    vm = build_view_model(_plan("process"))
    roles = [e["role"] for e in vm["entries"]]
    assert roles[0] == "start" and roles[-1] == "end"
    assert len(vm["story"]["journey"]) == len(vm["entries"])
    assert vm["story"]["takeaways"][1].startswith("End result")


def test_comparison_flags_highest_and_lowest_only_when_comparable():
    vm = build_view_model(_plan("comparison"))
    cost = next(r for r in vm["matrix"] if r["name"] == "Cost per month")
    assert cost["flags"].count("high") == 1 and cost["flags"].count("low") == 1
    text_row = next(r for r in vm["matrix"] if r["name"] == "Data privacy")
    assert not any(text_row["flags"])                                  # text values are never ranked


# ---------------------------------------------------------------- i18n + safety
def test_arabic_story_uses_arabic_wording():
    vm = build_view_model(_plan("arabic_process"))
    assert vm["lang"] == "ar"
    assert vm["story"]["chapters"]["steps"]["title"] == tr("ar", "ch_steps")
    assert vm["entries"][0]["step_label"] == tr("ar", "step_start")


def test_source_text_is_escaped_in_html_and_embedded_json():
    data = json.loads((SAMPLES / "process.json").read_text(encoding="utf-8"))
    data["sources"][0]["excerpt"] = "</script><img src=x onerror=alert(1)>"
    data["sources"][0]["label"] = "<b>label</b>"
    html = render_html(InfographicPlan.model_validate(data), True)
    assert "<img src=x" not in html and "</script><img" not in html
    assert "<b>label</b>" not in html


# ---------------------------------------------------------------- chart-ready metrics (LLM output hygiene)
from app.infographic.metric_normalization import cluster_metrics, coerce_numeric, unit_key


def test_numeric_text_is_coerced_but_labels_are_not():
    assert coerce_numeric("22%", None) == (22, "%")
    assert coerce_numeric("$41", None) == (41, "$")
    assert coerce_numeric("1,200 GW", None) == (1200, "GW")
    assert coerce_numeric("98", "USD") == (98, "USD")
    assert coerce_numeric("2025", None) == ("2025", None)            # a year is a label
    assert coerce_numeric("10-20", None) == ("10-20", None)          # ranges stay text
    assert coerce_numeric("Stays on the device", None)[0] == "Stays on the device"


def test_unit_spellings_normalize():
    assert unit_key("USD per MWh") == unit_key("usd/mwh") == unit_key("USD / MWh")
    assert unit_key("percent") == unit_key("%") and unit_key("minutes") == unit_key("minute")


def test_metric_clustering_merges_same_measure_not_different_ones():
    ids = cluster_metrics([
        ("Average cost", "USD/MWh"), ("Cost per MWh", "USD"), ("Cost", None),
        ("Installed capacity", "GW"), ("Capacity", None),
        ("Share of electricity", "%"), ("Cost", "%"),                 # same word, conflicting unit
    ])
    assert ids[0] == ids[1] == ids[2]
    assert ids[3] == ids[4]
    assert len({ids[0], ids[3], ids[5]}) == 3 and ids[6] != ids[0]


def test_messy_llm_output_still_produces_charts():
    """Numbers as text + inconsistent names/units used to render as cards only (0 charts)."""
    vm = build_view_model(_plan("electricity_statistics_messy"))
    assert len(vm["charts"]) >= 4 and vm["kpis"]
    cost = next(c for c in vm["charts"] if c["name"] == "Average cost")
    assert len(cost["bars"]) == 5 and all(b["display"].endswith("USD/MWh") for b in cost["bars"])
    assert all(b["id"] for c in vm["charts"] for b in c["bars"])


def test_same_unit_fallback_when_no_measure_is_shared():
    data = json.loads((SAMPLES / "electricity_statistics.json").read_text(encoding="utf-8"))
    words = ["alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel", "india", "juliet",
             "kilo", "lima", "mike", "november", "oscar", "papa", "quebec", "romeo", "sierra", "tango",
             "uniform", "victor", "whiskey", "xray", "yankee"]
    for i, item in enumerate(data["items"]):                          # every name unique, units shared
        for j, m in enumerate(item["metrics"]):
            m["name"] = words[i * 5 + j].title()
    vm = build_view_model(InfographicPlan.model_validate(data))
    assert any(c["name"].startswith("Values in") for c in vm["charts"])


# ---------------------------------------------------------------- compact mode / width
def test_compact_is_narrower_and_drops_duplicated_blocks():
    plan = _plan("electricity_statistics")
    full, small = build_view_model(plan), build_view_model(plan, compact=True)
    assert small["width"] < full["width"] and small["width"] <= 920
    assert small["kpis"] == [] and small["highlights"] == []
    assert len(small["story"]["takeaways"]) <= 2
    assert "headline" not in small["story"]["chapters"]               # no KPI chapter without KPIs
    html = render_html(plan, False, compact=True)
    assert "is-compact" in html and "kpi-strip" not in html.split("</style>")[1]


def test_explicit_width_wins_and_is_clamped():
    plan = _plan("statistics")
    assert build_view_model(plan, compact=True, width=700)["width"] == 700
    assert build_view_model(plan, width=100)["width"] == 480
    assert build_view_model(plan, width=99999)["width"] == 2400


def test_compact_process_never_exceeds_three_columns():
    assert build_view_model(_plan("stress_process"), compact=True)["cols"] <= 3


def test_compact_timeline_is_a_single_narrow_column():
    vm = build_view_model(_plan("timeline"), compact=True)
    assert vm["width"] <= 760
    css = (Path(__file__).parents[1] / "templates" / "story.css").read_text(encoding="utf-8")
    assert ".is-compact .t-row { grid-template-columns:34px" in css


# ---------------------------------------------------------------- summary page layout
def test_summary_layout_works_for_every_plan_type():
    for path in SAMPLES.glob("*.json"):
        plan = _plan(path.stem)
        vm = build_view_model(plan, layout="summary")
        assert vm["kind"] == "summary" and vm["base_kind"] in {"process", "timeline", "comparison", "statistics"}
        assert vm["sum_points"] and vm["sum_stats"] and vm["width"] == 940
        for interactive in (False, True):
            html = render_html(plan, interactive, layout="summary")
            assert 'class="sticky"' in html and 'class="bottomline"' in html and "<h1>" in html and 'class="pi ' in html


def test_summary_numbers_are_computed_not_invented():
    vm = build_view_model(_plan("electricity_statistics"), layout="summary")
    values = [s["value"] for s in vm["sum_stats"]]
    assert "40.8×" in values                                           # 490 / 12, the largest spread
    assert len(values) == len(set(values)) and len(values) <= 4
    assert len(vm["sum_points"]) == 5 and vm["sum_more"] == 0


def test_summary_caps_cards_and_compact_shrinks_it():
    big = build_view_model(_plan("stress_process"), layout="summary")
    assert len(big["sum_points"]) <= 6 and big["sum_more"] == len(big["entries"]) - len(big["sum_points"])
    small = build_view_model(_plan("stress_process"), layout="summary", compact=True)
    assert len(small["sum_points"]) <= 4 and small["width"] == 760


def test_summary_timeline_and_process_scaffolding():
    tl = build_view_model(_plan("timeline"), layout="summary")
    assert tl["story"]["ruler"] and tl["sum_points"][1]["gap_label"] == "6 years later"
    pr = build_view_model(_plan("process"), layout="summary")
    assert len(pr["story"]["journey"]) == len(pr["entries"]) and pr["sum_points"][0]["role"] == "start"


def test_layout_override_forces_other_layouts_and_unknown_is_ignored():
    plan = _plan("statistics")
    assert build_view_model(plan, layout="comparison")["kind"] == "comparison"
    assert build_view_model(plan, layout="nonsense")["kind"] == "statistics"
    assert build_view_model(plan, layout="auto")["kind"] == "statistics"


def test_poster_pictograms_follow_the_item_words_and_donut_for_percentages():
    from app.infographic.poster_icons import icon_svg, pick_icon
    assert pick_icon(["Solar"]) == "sun" and pick_icon(["Bus"]) == "bus" and pick_icon(["Deployment"]) == "rocket"
    assert pick_icon(["Model Training"]) == "bulb"            # "training" is not the metro "train"
    assert pick_icon(["zzz"], 0) != pick_icon(["zzz"], 1)      # unknown topics rotate, never crash
    assert "<svg" in str(icon_svg("sun")) and "<svg" in str(icon_svg("no-such-icon"))
    vm = build_view_model(_plan("statistics"), layout="summary")
    assert any(s["pct"] is not None for s in vm["sum_stats"])  # 32% -> donut ring
    assert "donut" in render_html(_plan("statistics"), False, layout="summary")


def test_poster_has_no_external_dependencies():
    html = render_html(_plan("process"), True, layout="summary")
    assert "http://" not in html.replace("http://www.w3.org/2000/svg", "") and "https://" not in html
