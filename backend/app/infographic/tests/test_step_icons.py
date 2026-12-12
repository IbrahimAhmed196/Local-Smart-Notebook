"""Offline tests for optional per-item icon attachment."""
from app.infographic.schema import InfographicPlan


def _plan():
    return InfographicPlan.model_validate({
        "title": "Simple process", "subtitle": "", "type": "process",
        "summary": "A three-step process.",
        "items": [
            {"id": "step_1", "title": "Prepare", "description": "Prepare materials.", "metrics": [], "source_refs": ["src_1"]},
            {"id": "step_2", "title": "Build", "description": "Build the result.", "metrics": [], "source_refs": ["src_1"]},
        ],
        "sources": [{"id": "src_1", "label": "Test source", "excerpt": "Prepare materials and build the result."}],
    })


def test_icon_field_is_optional_and_serializable():
    plan = _plan()
    assert plan.items[0].icon_data_url is None
    plan.items[0].icon_data_url = "data:image/png;base64,ZmFrZQ=="
    payload = plan.model_dump(mode="json")
    assert payload["items"][0]["icon_data_url"].startswith("data:image/png;base64,")


def test_generate_step_icons_attaches_icons_without_loading_model(monkeypatch):
    import app.infographic.image_generation as images
    plan = _plan()
    calls = []
    monkeypatch.setattr(images, "_render_cached", lambda prompt, key, size: calls.append((key, size)) or "data:image/png;base64,ZmFrZQ==")
    monkeypatch.setattr(images, "CACHE_DIR", __import__("pathlib").Path("/tmp/nonexistent-icon-cache-test"))
    generated = images.generate_step_icons(plan)
    assert generated == 2
    assert len(calls) == 2
    assert all(item.icon_data_url.startswith("data:image/png;base64,") for item in plan.items)
