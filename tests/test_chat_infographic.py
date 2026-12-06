"""Test infographic generation via chat."""
from pathlib import Path
import pytest

from app.artifacts import manager as artifact_manager
from app.database.models import Infographic
from app.infographic.schema import InfographicPlan
import app.infographic.pipeline as pipeline_module
import app.infographic.rendering as rendering_module
from tests.test_chat import make_conversation


@pytest.fixture()
def mock_infographic(monkeypatch):
    sample_plan = InfographicPlan(
        schema_version="1.0",
        title="Test Infographic",
        subtitle="Test Subtitle",
        type="process",
        summary="A test summary",
        items=[
            {
                "id": "step_1",
                "title": "First Step",
                "description": "Do something",
                "date": None,
                "metrics": [],
                "source_refs": ["src_1"],
            }
        ],
        sources=[
            {
                "id": "src_1",
                "label": "Test Source",
                "page": 1,
                "excerpt": "Do something first",
            }
        ],
    )
    monkeypatch.setattr(pipeline_module, "generate_infographic_plan", lambda report: sample_plan)

    class MockRendered:
        content = b"\x89PNG\r\n\x1a\nfake_png"
        media_type = "image/png"
        extension = "png"

    async def fake_render(plan, output_format="png", scale=2.0):
        return MockRendered()

    monkeypatch.setattr(rendering_module, "render_infographic", fake_render)
    return sample_plan


def test_ask_infographic_generates_and_stores_artifact(client, auth, notebook_id, mock_infographic):
    conv = make_conversation(client, auth, notebook_id)
    r = client.post(
        f"/conversations/{conv['id']}/ask",
        json={"content": "Here is report data: ...", "feature": "infographic"},
        headers=auth,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["user_message"]["feature"] == "infographic"
    assert body["assistant_message"]["feature"] == "infographic"
    assert body["assistant_message"]["artifact_path"] is not None
    assert body["assistant_message"]["image_url"] is not None
    assert body["assistant_message"]["image_url"].startswith("/artifacts/")

    # Check artifact retrieval
    art_r = client.get(body["assistant_message"]["image_url"])
    assert art_r.status_code == 200
    assert art_r.headers["content-type"] == "image/png"
    assert art_r.content == b"\x89PNG\r\n\x1a\nfake_png"


def test_generated_infographic_is_saved_in_database_and_listed_per_notebook(
    client, db, login, make_notebook, mock_infographic
):
    alice = login("alice_info@example.com")
    bob = login("bob_info@example.com")
    nb_id = make_notebook(alice, "Visuals NB")

    conv = make_conversation(client, alice, nb_id)
    other_conv = make_conversation(client, alice, nb_id)

    up = client.post(
        "/documents",
        data={"notebook_id": nb_id, "conversation_id": conv["id"]},
        files={"file": ("summary.txt", b"Solar output rose 42% in 2025.", "text/plain")},
        headers=alice,
    )
    assert up.status_code == 201, up.text
    doc = up.json()

    # Other chat in the same notebook cannot use `conv`'s private file
    cross_r = client.post(
        f"/conversations/{other_conv['id']}/ask",
        json={
            "content": "Create a process infographic",
            "feature": "infographic",
            "file_id": doc["id"],
        },
        headers=alice,
    )
    assert cross_r.status_code == 404

    r = client.post(
        f"/conversations/{conv['id']}/ask",
        json={
            "content": "Create a process infographic",
            "feature": "infographic",
            "file_id": doc["id"],
        },
        headers=alice,
    )
    assert r.status_code == 200, r.text
    msg = r.json()["assistant_message"]

    # 1) Saved in `infographics` SQLite table with plan JSON + PNG bytes + source metadata
    rows = db.query(Infographic).filter(Infographic.notebook_id == nb_id).all()
    assert len(rows) == 1
    saved = rows[0]
    assert saved.title == "Test Infographic"
    assert saved.document_id == doc["id"]
    assert saved.source_filename == "summary.txt"
    assert saved.plan["title"] == "Test Infographic"
    assert saved.image_data == b"\x89PNG\r\n\x1a\nfake_png"

    # 2) Listed via GET /api/infographic/notebooks/{notebook_id} (and filtered per conversation_id)
    list_r = client.get(
        f"/api/infographic/notebooks/{nb_id}",
        params={"conversation_id": conv["id"]},
        headers=alice,
    )
    assert list_r.status_code == 200
    items = list_r.json()
    assert len(items) == 1
    assert items[0]["id"] == saved.id
    assert items[0]["source_filename"] == "summary.txt"

    other_list_r = client.get(
        f"/api/infographic/notebooks/{nb_id}",
        params={"conversation_id": other_conv["id"]},
        headers=alice,
    )
    assert other_list_r.status_code == 200
    assert other_list_r.json() == []

    # 3) Served directly from SQLite via /api/infographic/saved/{id}/image (and privacy-checked)
    img_r = client.get(f"/api/infographic/saved/{saved.id}/image", headers=alice)
    assert img_r.status_code == 200
    assert img_r.content == b"\x89PNG\r\n\x1a\nfake_png"
    assert client.get(f"/api/infographic/saved/{saved.id}/image", headers=bob).status_code == 404

    # 4) Even if the disk artifact file is deleted, /artifacts/... still serves from SQLite DB!
    artifact_manager.resolve(msg["artifact_path"]).unlink(missing_ok=True)
    fallback_r = client.get(msg["image_url"])
    assert fallback_r.status_code == 200
    assert fallback_r.content == b"\x89PNG\r\n\x1a\nfake_png"

