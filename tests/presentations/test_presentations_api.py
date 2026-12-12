from io import BytesIO

import pytest
from pptx import Presentation as PptxPresentation

from app.core.config import settings
from app.database.models import Presentation, PresentationStatus
from app.presentations.data import limits
from app.presentations.schemas.layouts import SLIDE_LAYOUTS
from app.services import presentation_service as service


@pytest.fixture()
def created_presentation(client, auth, notebook_id, fake_generator):
    response = client.post(
        f"/notebooks/{notebook_id}/presentations",
        headers=auth,
        json={
            "topic": "Sales review",
            "num_slides": 6,
            "include_sources_slide": True,
        },
    )
    assert response.status_code == 202, response.text
    return response.json()


def test_create_poll_edit_download_delete(client, auth, notebook_id, created_presentation, fake_generator):
    presentation_id = created_presentation["id"]
    url = f"/presentations/{presentation_id}"

    # Inline jobs finish before the create request returns.
    assert created_presentation["status"] == PresentationStatus.COMPLETED

    response = client.get(url, headers=auth)
    assert response.status_code == 200
    assert response.json()["stage"] == "done"
    assert response.json()["download_url"].endswith(f"{url}/download")

    response = client.get(
        f"/notebooks/{notebook_id}/presentations",
        headers=auth,
    )
    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [presentation_id]

    response = client.get(f"{url}/deck", headers=auth)
    assert response.status_code == 200
    deck = response.json()
    deck["slides"][0]["title"] = "Edited through the API"
    deck["slides"][0]["speaker_notes"] = "API edit notes."

    response = client.put(f"{url}/deck", headers=auth, json=deck)
    assert response.status_code == 200
    assert response.json()["status"] == PresentationStatus.COMPLETED

    response = client.get(f"{url}/deck", headers=auth)
    assert response.status_code == 200
    assert response.json() == deck
    assert len(fake_generator.calls) == 1

    response = client.get(f"{url}/download", headers=auth)
    assert response.status_code == 200
    assert response.headers["content-type"] == (
        "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    )
    assert "attachment" in response.headers["content-disposition"]

    reopened = PptxPresentation(BytesIO(response.content))
    assert reopened.slides[0].shapes.title.text == "Edited through the API"
    assert reopened.slides[0].notes_slide.notes_text_frame.text == "API edit notes."

    response = client.delete(url, headers=auth)
    assert response.status_code == 204
    assert response.content == b""

    assert client.get(url, headers=auth).status_code == 404
    assert client.get(f"{url}/deck", headers=auth).status_code == 404
    assert client.get(f"{url}/download", headers=auth).status_code == 404


def test_failed_generation_is_visible_when_polled(client, auth, notebook_id, fake_generator):
    fake_generator.error = RuntimeError("Generation failed")

    response = client.post(
        f"/notebooks/{notebook_id}/presentations",
        headers=auth,
        json={"topic": "Sales review", "num_slides": 6},
    )
    assert response.status_code == 202
    url = f"/presentations/{response.json()['id']}"

    response = client.get(url, headers=auth)
    assert response.status_code == 200
    assert response.json()["status"] == PresentationStatus.FAILED
    assert response.json()["error"] == "RuntimeError: Generation failed"
    assert response.json()["download_url"] is None

    assert client.get(f"{url}/deck", headers=auth).status_code == 409
    assert client.get(f"{url}/download", headers=auth).status_code == 409


@pytest.mark.parametrize(
    "status",
    [PresentationStatus.PENDING, PresentationStatus.RUNNING],
)
def test_active_presentation_returns_conflicts(client, auth, notebook_id, db, sample_deck, status):
    presentation = Presentation(
        notebook_id=notebook_id,
        title="Busy presentation",
        status=status,
        options={},
    )
    db.add(presentation)
    db.commit()
    url = f"/presentations/{presentation.id}"

    assert client.get(url, headers=auth).json()["status"] == status
    assert client.get(f"{url}/deck", headers=auth).status_code == 409
    assert client.get(f"{url}/download", headers=auth).status_code == 409

    response = client.put(
        f"{url}/deck",
        headers=auth,
        json=sample_deck.model_dump(mode="json"),
    )
    assert response.status_code == 409


def test_other_users_cannot_access_presentations(client, auth, login, notebook_id, created_presentation, sample_deck):
    other_auth = login("other@example.com")
    presentation_id = created_presentation["id"]

    # Existing private IDs and missing IDs must both return 404.
    for target_id in (presentation_id, presentation_id + 9999):
        url = f"/presentations/{target_id}"

        for method, suffix in [
            ("GET", ""),
            ("GET", "/deck"),
            ("PUT", "/deck"),
            ("GET", "/download"),
            ("DELETE", ""),
        ]:
            kwargs = {"headers": other_auth}
            if method == "PUT":
                kwargs["json"] = sample_deck.model_dump(mode="json")

            response = client.request(method, url + suffix, **kwargs)
            assert response.status_code == 404, response.text

    notebook_url = f"/notebooks/{notebook_id}/presentations"

    assert client.get(notebook_url, headers=other_auth).status_code == 404
    response = client.post(
        notebook_url,
        headers=other_auth,
        json={"topic": "Unauthorized creation"},
    )
    assert response.status_code == 404

    # The unsuccessful DELETE must not remove the owner's presentation.
    response = client.get(
        f"/presentations/{presentation_id}",
        headers=auth,
    )
    assert response.status_code == 200


def test_missing_artifact_returns_404(client, auth, created_presentation, db):
    presentation = db.get(Presentation, created_presentation["id"])
    service.get_download(presentation).unlink()

    response = client.get(
        f"/presentations/{presentation.id}/download",
        headers=auth,
    )
    assert response.status_code == 404


@pytest.mark.parametrize(
    "payload, field",
    [
        ({"num_slides": 2}, "num_slides"),
        ({"num_slides": 21}, "num_slides"),
        ({"document_ids": []}, "document_ids"),
        ({"document_ids": [9999]}, "document_ids"),
        ({"num_slides": "auto", "min_slides": 6, "max_slides": 4}, "max_slides"),
        ({"num_slides": None, "min_slides": 2}, "min_slides"),
        ({"num_slides": None, "max_slides": 21}, "max_slides"),
        ({"num_slides": 6, "max_slides": 10}, "num_slides"),
    ],
)
def test_invalid_create_returns_field_errors_before_generation(client, auth, notebook_id, fake_generator, payload, field):
    response = client.post(
        f"/notebooks/{notebook_id}/presentations", headers=auth, json={"topic": "Sales review", **payload},
    )
    assert response.status_code == 422, response.text
    assert any(error["loc"] == ["body", field] for error in response.json()["detail"])
    assert fake_generator.calls == []


@pytest.mark.parametrize("count", [None, "auto"])
def test_create_passes_automatic_slide_bounds_to_the_job(client, auth, notebook_id, fake_generator, count):
    response = client.post(
        f"/notebooks/{notebook_id}/presentations",
        headers=auth,
        json={"topic": "Sales review", "num_slides": count, "min_slides": 4, "max_slides": 7},
    )
    assert response.status_code == 202, response.text
    options = fake_generator.calls[0]["options"]
    assert (options["num_slides"], options["min_slides"], options["max_slides"]) == (count, 4, 7)


def test_options_match_create_validation_and_actual_capabilities(client, auth, notebook_id, monkeypatch, fake_generator):
    monkeypatch.setattr(settings, "min_presentation_slides", 4)
    monkeypatch.setattr(settings, "max_presentation_slides", 6)
    response = client.get("/presentations/options", headers=auth)
    assert response.status_code == 200
    options = response.json()
    assert (options["min_slides"], options["max_slides"], options["default_slides"]) == (4, 6, 6)
    assert options["layouts"] == list(SLIDE_LAYOUTS)
    assert options["chart_types"] == ["bar", "line", "pie"]
    assert options["languages"] == ["en", "ar"]
    assert options["image_modes"] == ["none"]
    assert options["supports_auto_slide_count"] is True
    assert options["chart_limits"]["max_series"] == limits.MAX_CHART_SERIES
    assert options["table_limits"]["max_columns"] == limits.MAX_TABLE_COLUMNS

    url = f"/notebooks/{notebook_id}/presentations"
    response = client.post(url, headers=auth, json={"topic": "Sales review"})
    assert response.status_code == 202, response.text
    assert response.json()["options"]["num_slides"] == options["default_slides"]
    response = client.post(url, headers=auth, json={"topic": "Sales review", "num_slides": 7})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "num_slides"]


def test_create_with_conversation_persists_assistant_presentation_message(
    client, auth, notebook_id, fake_generator
):
    conv_res = client.post(
        "/conversations",
        headers=auth,
        json={"notebook_id": notebook_id, "title": "Deck Chat"},
    )
    assert conv_res.status_code == 201, conv_res.text
    conv_id = conv_res.json()["id"]

    other_conv_res = client.post(
        "/conversations",
        headers=auth,
        json={"notebook_id": notebook_id, "title": "Other Chat"},
    )
    other_conv_id = other_conv_res.json()["id"]

    pres_res = client.post(
        f"/notebooks/{notebook_id}/presentations",
        headers=auth,
        json={
            "topic": "Quarterly executive review",
            "num_slides": 6,
            "theme": "modern",
            "conversation_id": conv_id,
        },
    )
    assert pres_res.status_code == 202, pres_res.text
    pres = pres_res.json()
    pres_id = pres["id"]
    assert pres["status"] == PresentationStatus.COMPLETED

    # Conversation messages must contain a user prompt + an assistant presentation artifact
    hist_res = client.get(f"/conversations/{conv_id}", headers=auth)
    assert hist_res.status_code == 200
    msgs = hist_res.json()["messages"]
    assert len(msgs) == 2
    assert msgs[0]["sender"] == "user"
    assert msgs[0]["feature"] == "presentation"
    assert msgs[0]["content"] == "Quarterly executive review"

    assert msgs[1]["sender"] == "assistant"
    assert msgs[1]["feature"] == "presentation"
    assert msgs[1]["artifact_type"] == "presentation"
    assert msgs[1]["artifact_path"] == f"presentation:{pres_id}"
    assert "ready" in msgs[1]["content"].lower()

    # Optional conversation_id filter on list_presentations scopes per chat
    scoped = client.get(
        f"/notebooks/{notebook_id}/presentations?conversation_id={conv_id}",
        headers=auth,
    )
    assert scoped.status_code == 200
    assert [item["id"] for item in scoped.json()] == [pres_id]

    empty_scoped = client.get(
        f"/notebooks/{notebook_id}/presentations?conversation_id={other_conv_id}",
        headers=auth,
    )
    assert empty_scoped.status_code == 200
    assert empty_scoped.json() == []

