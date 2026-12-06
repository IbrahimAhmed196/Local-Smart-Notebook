from types import SimpleNamespace

import pytest

from app.presentations import generator as deck_generation
from app.presentations.context.schemas import ContextFact, DocumentContext, PresentationContext
from app.presentations.context.selection import select_facts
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
                "slide_number": 1,
                "title": "Introduction",
                "purpose": "Introduce the review",
                "layout_type": "title",
            },
            {
                "slide_number": 2,
                "title": "Conclusion",
                "purpose": "Summarise the review",
                "layout_type": "conclusion",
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
        context=PresentationContext(),
    )

    assert outline.presentation_title == "User title"
    assert [slide.slide_number for slide in outline.slides] == [1, 2]
    assert outline.slides[0].layout_type == "title"
    assert outline.slides[0].title == "User title"

    call = client.calls[0]
    assert call["schema"] is PresentationOutlineResponse
    assert "NUMBER OF SLIDES: exactly 2" in call["prompt"]
    assert "There are no usable spreadsheets" in call["prompt"]
    assert call["temperature"] == 0.3
    assert call["num_ctx"] == 8192


def test_invalid_outline_schema_gets_correction_feedback(scripted_llm):
    client = scripted_llm({"slides": []}, outline_response())
    options = PresentationCreate(topic="Sales review", num_slides=3).model_dump()
    outline = generate_outline(client, options, PresentationContext())
    assert len(outline.slides) == 2 and not outline.warnings
    assert "ValidationError" in client.calls[1]["prompt"]


@pytest.mark.parametrize("count", [3, 5, 6])
def test_auto_outline_uses_bounds_and_reserves_sources(scripted_llm, count):
    draft = outline_response()
    opening, ending = draft["slides"]
    draft["slides"] = [
        opening,
        *[
            {"slide_number": i, "title": f"Topic {i}", "purpose": f"Review topic {i}.", "layout_type": "bullet_points"}
            for i in range(2, count)
        ],
        {**ending, "slide_number": count},
    ]
    client = scripted_llm(*([draft] * (3 if count == 6 else 1)))
    options = PresentationCreate(topic="Sales review", num_slides="auto", min_slides=4, max_slides=6).model_dump()
    outline = generate_outline(client, options, PresentationContext())
    assert len(outline.slides) == min(count, 5)
    assert "NUMBER OF SLIDES: between 3 and 5" in client.calls[0]["prompt"]
    assert outline.slides[-1].layout_type == "conclusion"


def test_short_outline_gets_feedback_and_the_revised_outline_is_used(scripted_llm):
    short = outline_response()
    opening, ending = short["slides"]
    fixed = {**short, "slides": [
        opening,
        {"slide_number": 2, "title": "Revenue", "purpose": "Describe revenue.", "layout_type": "bullet_points"},
        {**ending, "slide_number": 3},
    ]}
    client = scripted_llm(short, fixed)
    options = PresentationCreate(topic="Sales review", num_slides=None, min_slides=4, max_slides=6).model_dump()
    outline = generate_outline(client, options, PresentationContext())
    assert "Expected 3 to 5 outline slides, received 2" in client.calls[1]["prompt"]
    assert len(outline.slides) == 3 and not outline.warnings


def test_persistent_invalid_outline_is_repaired_with_warnings(scripted_llm):
    draft = outline_response()
    draft["slides"] = [
        {"slide_number": 4, "title": "Open", "purpose": "Introduce the review.", "layout_type": "bullet_points"},
        {"slide_number": 5, "title": "Revenue", "purpose": "Present results.", "layout_type": "chart",
         "source_hints": ["doc99-f9"]},
        {"slide_number": 6, "title": "Revenue", "purpose": "Present results.", "layout_type": "bullet_points"},
        {"slide_number": 7, "title": "Sources", "purpose": "List references.", "layout_type": "bullet_points"},
    ]
    client = scripted_llm(draft, draft, draft)
    options = PresentationCreate(topic="Sales review", num_slides=5).model_dump()
    outline = generate_outline(client, options, PresentationContext())
    assert [item.layout_type for item in outline.slides] == ["title", "bullet_points", "conclusion"]
    assert [item.slide_number for item in outline.slides] == [1, 2, 3]
    assert outline.slides[1].source_hints == []
    issues = " ".join(outline.warnings)
    for issue in ("Sources slide", "duplicate title", "duplicate purpose", "doc99-f9", "requested minimum was 4"):
        assert issue in issues


def test_outline_has_complete_summaries_and_page_linked_facts_from_each_document(scripted_llm):
    documents = []
    for number in range(1, 6):
        filename = f"report-{number}.pdf"
        documents.append(DocumentContext(
            document_id=number,
            filename=filename,
            summary="Background text. " * 20 + f"Summary ending {number}.",
            facts=[
                ContextFact(fact_id=f"doc{number}-f1", document_id=number, filename=filename,
                            text=f"Operating result {number}.", page=2, section="Operations"),
                ContextFact(fact_id=f"doc{number}-f2", document_id=number, filename=filename,
                            text=f"Final recommendation {number}.", page=8, section="Recommendations"),
            ],
        ))
    skipped = DocumentContext(
        document_id=6, filename="unreadable.pdf", status="unreadable", summary="Unusable carried-over text."
    )
    context = PresentationContext(documents=[*documents, skipped])
    answer = outline_response()
    answer["slides"][1].update(
        layout_type="conclusion", source_hints=[f"doc{n}:p8" for n in range(1, 6)]
    )
    client = scripted_llm(answer)
    options = PresentationCreate(topic="Compare the reports", num_slides=3).model_dump()

    outline = generate_outline(client, options, context)

    prompt = client.calls[0]["prompt"]
    assert "CONTEXT OVERVIEW:" in prompt and "exact fact, document, or page IDs" in prompt
    assert "Unusable carried-over text" not in prompt
    for document in documents:
        n = document.document_id
        assert f'[doc{n}] "{document.filename}"' in prompt
        assert f"Summary ending {n}." in prompt
        assert f"[doc{n}-f1] [doc{n}:p2] (Operations) Operating result {n}." in prompt
        assert f"[doc{n}-f2] [doc{n}:p8] (Recommendations) Final recommendation {n}." in prompt
    assert [fact.fact_id for fact in select_facts(context, outline.slides[-1])] == [
        f"doc{n}-f2" for n in range(1, 6)
    ]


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
