"""Regression tests for topic-specific, always-visible infographic visuals."""
import json
from pathlib import Path

from app.infographic.rendering import render_html
from app.infographic.schema import InfographicPlan
from app.infographic.view_model import build_view_model

SAMPLES = Path(__file__).parents[1] / "samples"


def _load_sample(name: str) -> InfographicPlan:
    return InfographicPlan.model_validate(json.loads((SAMPLES / f"{name}.json").read_text(encoding="utf-8")))


def test_process_always_has_topic_visuals():
    plan = _load_sample("process")
    vm = build_view_model(plan)
    assert all(item["visual_symbol"] for item in vm["entries"])
    html = render_html(plan)
    assert "visual-process" in html
    assert "hero-mini-process" in html


def test_timeline_has_milestone_cards_and_visual_markers():
    plan = _load_sample("timeline")
    vm = build_view_model(plan)
    assert all(item["visual_symbol"] for item in vm["entries"])
    html = render_html(plan)
    assert "timeline-card-top" in html
    assert "MILESTONE 01" in html
    assert "hero-mini-timeline" in html


def test_comparison_has_matrix_and_numeric_comparison_visuals():
    plan = _load_sample("comparison")
    vm = build_view_model(plan)
    assert vm["matrix"]
    assert vm["comparison_charts"]
    html = render_html(plan)
    assert "comparison-visuals" in html
    assert "visual-comparison" in html


def test_statistics_has_kpi_cards_and_charts():
    plan = _load_sample("statistics")
    vm = build_view_model(plan)
    assert vm["kpis"]
    assert vm["charts"]
    html = render_html(plan)
    assert "kpi-strip" in html
    assert "bar-fill" in html
