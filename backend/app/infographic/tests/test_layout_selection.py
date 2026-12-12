"""Offline tests for layout selection; no Ollama server is required."""
from app.infographic.layout_selection import select_layout

def _data(items, **kwargs):
    return {"title": "Example", "subtitle": "", "summary": "Summary", "items": items, **kwargs}

def test_dates_select_timeline_without_ai():
    items = [
        {"title": "Launch", "date": "2020-01-01", "metrics": []},
        {"title": "Expansion", "date": "2022-01-01", "metrics": []},
    ]
    decision = select_layout("History and milestones", _data(items), use_ai=False)
    assert decision.layout == "timeline"

def test_ordered_steps_select_process_without_ai():
    items = [
        {"title": "Step 1: Prepare", "metrics": []},
        {"title": "Step 2: Build", "metrics": []},
        {"title": "Step 3: Review", "metrics": []},
    ]
    decision = select_layout("Process workflow:\n1. Prepare\n2. Build\n3. Review", _data(items), use_ai=False)
    assert decision.layout == "process"

def test_comparison_selects_comparison_without_ai():
    items = [
        {"title": "Option A", "metrics": [{"name": "Cost", "value": 10, "unit": "USD"}]},
        {"title": "Option B", "metrics": [{"name": "Cost", "value": 20, "unit": "USD"}]},
    ]
    decision = select_layout("Compare these two options", _data(items), use_ai=False)
    assert decision.layout == "comparison"

def test_general_numeric_content_selects_statistics_without_ai():
    items = [
        {"title": "Capacity", "metrics": [{"name": "Capacity", "value": 100, "unit": "GW"}]},
        {"title": "Investment", "metrics": [{"name": "Investment", "value": 200, "unit": "USD"}]},
    ]
    decision = select_layout("Key statistics and data", _data(items), use_ai=False)
    assert decision.layout == "statistics"

def test_ai_infeasible_choice_falls_back(monkeypatch):
    import app.infographic.layout_selection as engine
    items = [{"title": "General concept", "metrics": []}]
    monkeypatch.setattr(engine, "_ollama_choice", lambda features, scores: ("timeline", "date-based", 0.99))
    decision = engine.select_layout("A general explanation", _data(items), use_ai=True)
    assert decision.layout != "timeline"
