from types import SimpleNamespace

import pytest

from app.presentations import generator as deck_generation
from app.presentations.outline import generate_outline
from app.presentations.schemas.slide_content import SlideContentDraft
from app.presentations.schemas.outline import PresentationOutlineResponse
from app.schemas.presentations import PresentationCreate


def outline_response():
    return {
        "presentation_title": "Model title",
        "target_audience": "Managers",
        "slides": [
            {
                "slide_number": 10,
                "title": "Introduction",
                "purpose": "Introduce the review",
                "layout_type": "bullet_points",
            },
            {
                "slide_number": 20,
                "title": "Conclusion",
                "purpose": "Summarise the review",
                "layout_type": "bullet_points",
            },
        ],
    }


def test_outline_uses_scripted_client_and_cleans_response(scripted_llm):
    client = scripted_llm(outline_response())
    options = PresentationCreate(
        topic="Sales review",
        title="User title",
        num_slides=3,
        include_sources_slide=True,
    ).model_dump()

    outline = generate_outline(
        client,
        options,
        chunks=[],
        data_names=[],
    )

    assert outline.presentation_title == "User title"
    assert [slide.slide_number for slide in outline.slides] == [1, 2]
    assert outline.slides[0].layout_type == "title"
    assert outline.slides[0].title == "User title"

    call = client.calls[0]
    assert call["schema"] is PresentationOutlineResponse
    assert "NUMBER OF SLIDES: exactly 2" in call["prompt"]
    assert "There are no spreadsheets" in call["prompt"]
    assert call["temperature"] == 0.3
    assert call["num_ctx"] == 8192


def test_invalid_outline_schema_is_rejected(scripted_llm):
    client = scripted_llm({"slides": []})
    options = PresentationCreate(topic="Sales review").model_dump()

    with pytest.raises(RuntimeError, match="ValidationError"):
        generate_outline(
            client,
            options,
            chunks=[],
            data_names=[],
        )


@pytest.mark.parametrize("count", [3, 5, 6])
def test_auto_outline_uses_bounds_and_reserves_sources(scripted_llm, count):
    draft = outline_response()
    draft["slides"] = [
        {**draft["slides"][1], "slide_number": i, "title": f"Slide {i}"}
        for i in range(1, count + 1)
    ]
    client = scripted_llm(draft)
    options = PresentationCreate(topic="Sales review", num_slides="auto", min_slides=4, max_slides=6).model_dump()
    outline = generate_outline(client, options, chunks=[], data_names=[])
    assert len(outline.slides) == min(count, 5)
    assert "NUMBER OF SLIDES: between 3 and 5" in client.calls[0]["prompt"]


def test_auto_outline_rejects_returns_below_minimum(scripted_llm):
    client = scripted_llm(outline_response())
    options = PresentationCreate(topic="Sales review", num_slides=None, min_slides=4, max_slides=6).model_dump()
    with pytest.raises(ValueError, match="Expected 3 to 5 outline slides, received 2"):
        generate_outline(client, options, chunks=[], data_names=[])


@pytest.mark.parametrize("check_ready", [True, False])
def test_generator_uses_one_client_for_outline_and_slide_content(scripted_llm, check_ready):
    client = scripted_llm(
        outline_response(),
        '{"subtitle": "Sales overview", "speaker_notes": "Welcome."}',
        {
            "bullets": [
                {"text": "Review the findings", "source_ids": []},
                {"text": "Check the reporting period", "source_ids": []},
                {"text": "Identify gaps in the available data", "source_ids": []},
            ],
            "speaker_notes": "Discuss the findings.",
        },
    )
    generator = deck_generation.LocalLlmDeckGenerator(client=client, check_ready=check_ready)
    options = PresentationCreate(topic="Sales review", num_slides=3, include_sources_slide=True).model_dump()
    progress = []
    deck = generator.generate(
        notebook=SimpleNamespace(id=1),
        options=options,
        documents=[],
        progress=progress.append,
    )

    assert client.ready_checks == int(check_ready)
    assert len(deck.slides) == 2
    assert deck.slides[0].subtitle == "Sales overview"
    assert deck.slides[1].bullets[0].text == "Review the findings"
    assert [call["schema"] for call in client.calls] == [
        PresentationOutlineResponse,
        SlideContentDraft,
        SlideContentDraft,
    ]
    assert progress == [
        "reading documents",
        "outline",
        "content 0/2",
        "content 1/2",
        "content 2/2",
    ]
