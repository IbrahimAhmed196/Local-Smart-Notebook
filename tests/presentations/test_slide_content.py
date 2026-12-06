import json
from types import SimpleNamespace

import pandas as pd
import pytest

from app.core.config import settings
from app.llm import ollama_client
from app.llm.errors import LlmInvalidOutputError, LlmTimeoutError, LlmUnavailableError
from app.presentations.data import DataSource, sources_from_documents
from app.presentations.schemas.layouts import (
    get_layout,  # Week 6 presentation edits (ARC-06): limits come from the registry
)
from app.presentations.schemas.slide_content import (
    SLIDE_LAYOUTS,
    Bullet,
    ChartSpec,
    PresentationContent,
    SlideContentDraft,
    SourceChunk,
    TableSpec,
)
from app.presentations.schemas.outline import PresentationOutlineResponse, SlideOutlineItem
from app.presentations.slide_content_agent import (
    MAX_ATTEMPTS,
    NUM_CTX,
    TEMPERATURE,
    generate_presentation_content,
    generate_slide_content,
)
from tests.presentations.slide_samples import (
    SALES_DOCUMENT_ID,
    SAMPLES_DIR,
    FakeClient,
    build_sample_deck,
    mock_chunks,
    mock_outline,
    sample_drafts,
    sales_source,
    slide_number_of,
)


def item(layout="bullet_points", number=2, title="Key Findings", purpose="Summarise the results"):
    return SlideOutlineItem(slide_number=number, title=title, purpose=purpose, layout_type=layout)


def write(item_, client, chunks=None, data_files=(), **kw):
    return generate_slide_content(
        item_,
        presentation_title="Sales Review 2025",
        audience="Management team",
        chunks=mock_chunks(item_.slide_number) if chunks is None else chunks,
        data_files=data_files,
        client=client,
        **kw,
    )


def draft(*bullets, **kw):
    return SlideContentDraft(bullets=[Bullet(text=t, source_ids=ids) for t, ids in bullets], **kw)


FINDINGS = (
    ("Revenue grew 12 percent", ["S1"]),
    ("Laptops drove the growth", ["S1"]),
    ("North was the strongest market", ["S1"]),
)


# ---------------------------------------------------------------- bullets, citations, ids


def test_bullet_slide_keeps_the_text_and_turns_aliases_into_real_chunk_ids():
    client = FakeClient.sequence(
        draft(
            ("Revenue grew 12 percent", ["S1"]),
            ("Phones missed the target", ["S2", "S1"]),
            FINDINGS[2],
            speaker_notes="  Say this.  ",
        )
    )
    slide = write(item(), client)

    assert [b.text for b in slide.bullets] == ["Revenue grew 12 percent", "Phones missed the target", FINDINGS[2][0]]
    assert slide.bullets[0].source_ids == ["doc2-s2-a"]
    assert slide.bullets[1].source_ids == ["doc2-s2-b", "doc2-s2-a"]
    assert [(c.source_id, c.filename, c.page) for c in slide.citations] == [
        ("doc2-s2-a", "sales_report.pdf", 2),
        ("doc2-s2-b", "sales_report.pdf", 3),
    ]
    assert slide.speaker_notes == "Say this."
    assert slide.warnings == [] and slide.layout_type == "bullet_points"

    (call,) = client.calls
    assert "[S1]" in call["prompt"] and "[S2]" in call["prompt"]
    assert "doc2-s2-a" not in call["prompt"]  # the model only ever sees short ids
    assert call["schema"] is SlideContentDraft
    assert call["temperature"] == TEMPERATURE == 0.1 and call["num_ctx"] == NUM_CTX


def test_a_cited_id_that_does_not_exist_makes_the_agent_ask_once_more(
    scripted_llm,
):
    client = scripted_llm(
        draft(("Wrong", ["S9"]), *FINDINGS[1:]),
        draft(("Right", ["S1"]), *FINDINGS[1:]),
    )

    slide = write(item(), client)

    assert len(client.calls) == 2
    assert "CORRECTION" not in client.calls[0]["prompt"]
    assert "CORRECTION" in client.calls[1]["prompt"]
    assert "S9" in client.calls[1]["prompt"]

    assert len(slide.bullets) == 3 and slide.bullets[0].text == "Right"
    assert slide.bullets[0].source_ids == ["doc2-s2-a"]
    assert slide.warnings == []


def test_ids_that_are_still_invalid_after_the_retry_are_removed_and_reported():
    client = FakeClient.sequence(draft(("A", ["S9", "S1"])), draft(("B", ["S9", "S1"])))
    slide = write(item(), client)

    assert len(client.calls) == MAX_ATTEMPTS == 2
    assert slide.bullets[0].text == "B" and slide.bullets[0].source_ids == ["doc2-s2-a"]
    assert any("S9" in w for w in slide.warnings)
    real_ids = {c.chunk_id for c in mock_chunks(2)}
    assert {i for b in slide.bullets for i in b.source_ids} <= real_ids
    assert {c.source_id for c in slide.citations} <= real_ids


def test_a_bullet_without_a_citation_is_kept_but_reported():
    slide = write(item(), FakeClient.sequence(draft(("Cited", ["S1"]), ("Not cited", []), FINDINGS[2])))
    assert [b.text for b in slide.bullets] == ["Cited", "Not cited", FINDINGS[2][0]]
    assert len(slide.warnings) == 1 and slide.warnings[0].startswith("Slide 2 ('Key Findings'): ")
    assert slide.warnings[0].endswith("1 bullet(s) have no citation.")


def test_with_no_sources_nothing_can_be_cited_and_the_model_is_told_so():
    client = FakeClient.sequence(draft(("General", ["S1"])), draft(("General", ["S1"])))
    slide = write(item(), client, chunks=[])
    assert "No source text was found" in client.calls[0]["prompt"]
    assert slide.bullets[0].source_ids == [] and slide.citations == []


def test_only_the_first_chunks_are_shown_and_source_text_is_not_cut():
    many = [SourceChunk(chunk_id=f"c{i}", document_id=1, filename="f.txt", text="x" * 1500) for i in range(20)]

    client = FakeClient.sequence(draft(*FINDINGS))
    write(item(), client, chunks=many)
    prompt = client.calls[0]["prompt"]
    assert "[S6]" in prompt and "[S7]" not in prompt
    assert "x" * 1500 in prompt  # nothing is cut mid-sentence


# ---------------------------------------------------------------- layouts


def test_title_slide_has_only_a_subtitle():
    unwanted = draft(("ignored", []), subtitle=" Big picture ", speaker_notes="Welcome.")
    client = FakeClient.sequence(unwanted, unwanted)
    slide = write(item("title", 1, "Sales Review 2025"), client, chunks=[])
    assert slide.subtitle == "Big picture" and slide.bullets == [] and slide.layout_type == "title"
    assert "'bullets' has 1 entry, maximum 0" in client.calls[1]["prompt"]
    assert any("maximum 0" in warning for warning in slide.warnings)


def test_two_columns_keeps_both_columns_and_other_layouts_drop_the_right_one():
    two = SlideContentDraft(
        bullets=[Bullet(text="L1", source_ids=["S1"]), Bullet(text="L2", source_ids=["S1"])],
        right_bullets=[Bullet(text="R1", source_ids=["S2"]), Bullet(text="R2", source_ids=["S2"])],
    )
    slide = write(item("two_columns", 3), FakeClient.sequence(two))
    assert [b.text for b in slide.bullets] == ["L1", "L2"] and [b.text for b in slide.right_bullets] == ["R1", "R2"]
    assert [c.source_id for c in slide.citations] == ["doc2-s3-a", "doc2-s3-b"]

    single = write(item("bullet_points"), FakeClient.sequence(two, two))
    assert single.right_bullets == []


@pytest.mark.parametrize(
    "texts, issue",
    [
        ([f"Point {i}" for i in range(6)], "has 6 entries, maximum 5"),
        (["Only one point"], "only 1 bullet after removing blanks and duplicates, minimum 3"),
        (["a " * 17 + "word", "Two", "Three"], "has 18 words, maximum 16"),
        (["x" * 73, "Two", "Three"], "has 73 characters, maximum 72"),
    ],
)
def test_invalid_bullet_drafts_get_one_retry_with_the_exact_problem(texts, issue):
    rejected = draft(*[(text, ["S1"]) for text in texts])
    client = FakeClient.sequence(rejected, draft(*FINDINGS))
    slide = write(item(), client)
    assert len(client.calls) == 2 and issue in client.calls[1]["prompt"]
    assert [b.text for b in slide.bullets] == [text for text, _ in FINDINGS]
    assert slide.warnings == []


def test_persistent_bullet_violations_are_repaired_with_warnings():
    many = draft(
        ("• ", []), ("  • Revenue grew", ["S1"]), ("REVENUE   GREW", ["S1"]),
        ("Costs rose. " + "unneeded words " * 7, ["S1"]),
        ("x" * 80, ["S1"]),
        *[(f"Point {i}", ["S1"]) for i in range(4)],
    )
    client = FakeClient.sequence(many, many)
    slide = write(item(), client)
    assert len(client.calls) == 2
    assert [b.text for b in slide.bullets] == ["Revenue grew", "Costs rose.", "Point 0", "Point 1", "Point 2"]
    assert len(slide.bullets) == get_layout("bullet_points").max_bullets
    assert all(detail in slide.warnings[0] for detail in ("maximum 5", "is empty", "duplicates", "maximum 72"))


def test_persistent_shortfall_keeps_the_available_points_and_warns():
    few = draft(("One sourced result", ["S1"]))
    slide = write(item(), FakeClient.sequence(few, few))
    assert [b.text for b in slide.bullets] == ["One sourced result"]
    assert any("minimum 3" in warning for warning in slide.warnings)


def test_combined_budget_counts_the_title_takeaways_and_next_steps():
    spec = get_layout("conclusion")
    body = [(f"Takeaway {i} " + "market " * 10, ["S1"]) for i in range(spec.max_bullets)]
    steps = [Bullet(text=f"Next step {i} " + "review " * 10) for i in range(spec.max_next_steps)]
    long_slide = draft(*body, next_steps=steps)
    client = FakeClient.sequence(long_slide, long_slide)
    slide = write(item("conclusion"), client)
    total = len(slide.title) + sum(len(bullet.text) for bullet in slide.bullets + slide.next_steps)
    issue = f"characters combined, maximum {spec.max_slide_chars}"
    assert issue in client.calls[1]["prompt"] and issue in slide.warnings[0]
    assert total <= spec.max_slide_chars
    assert len(slide.bullets) == spec.max_bullets and slide.next_steps
    for actual, original in zip(slide.next_steps, steps):
        assert original.text.split()[:len(actual.text.split())] == actual.text.rstrip("…").split()


@pytest.mark.parametrize("raw", ["Bullets", "two column", "TWO-COLUMNS", "bullet_points"])
def test_layout_names_are_tolerated(raw):
    sample = sample_drafts()[3 if "column" in raw.lower() else 2]
    slide = write(item(raw), FakeClient.sequence(sample))
    assert slide.layout_type in SLIDE_LAYOUTS and slide.warnings == []


def test_an_unknown_layout_becomes_bullet_points_with_a_warning():
    # OUT-01: the outline schema rejects 'timeline' now, but an outline stored earlier could still hold one,
    # so build the item without validation to keep testing the slide writer's own fallback.
    old_item = SlideOutlineItem.model_construct(
        slide_number=2, title="Key Findings", purpose="Summarise the results", layout_type="timeline"
    )
    slide = write(old_item, FakeClient.sequence(draft(*FINDINGS)))
    assert slide.layout_type == "bullet_points"
    assert any("timeline" in w for w in slide.warnings)


# ---------------------------------------------------------------- charts and tables


def test_chart_values_come_from_the_file_and_the_model_never_sees_them():
    spec = ChartSpec(
        chart_type="bar", title="Revenue", document_id=SALES_DOCUMENT_ID, x_column="region", y_columns=["revenue"]
    )
    # Week 6 presentation edits (DAT-06): a chart slide is written twice, the second time from the data facts
    client = FakeClient.sequence(draft(("North leads", ["S1"]), chart=spec), draft(("North earns 200,000", ["D4"])))
    slide = write(item("chart", 4), client, data_files=[sales_source()])

    assert slide.layout_type == "chart" and slide.table is None
    assert slide.chart.categories == ["North", "South", "East", "West"]
    assert slide.chart.series[0].values == [200000.0, 155000.0, 122000.0, 155000.0]  # computed by pandas
    prompt = client.calls[0]["prompt"]
    assert (
        'document_id=1, file "sample_sales.csv"' in prompt
        and "Region (text)" in prompt
        and "Revenue (number)" in prompt
    )
    # DAT-05: labels and ranges may be shown, but no computed value (a total per region) is in the first prompt
    assert "200000" not in prompt and "155000" not in prompt and "DATA FACTS" not in prompt
    assert "DATA FACTS" in client.calls[1]["prompt"] and "200,000" in client.calls[1]["prompt"]


def test_a_chart_naming_a_missing_column_gets_a_catalog_based_retry():
    spec = ChartSpec(
        chart_type="bar", title="x", document_id=SALES_DOCUMENT_ID, x_column="Region", y_columns=["Profit"]
    )
    client = FakeClient.sequence(
        draft(("North leads", ["S1"]), chart=spec),
        draft(("North leads", ["S1"]), chart=spec.model_copy(update={"y_columns": ["Revenue"]})),
        draft(("North leads", ["D4"])),
    )
    slide = write(item("chart", 4), client, data_files=[sales_source()])
    assert slide.chart is not None and slide.layout_type == "chart"
    feedback = client.calls[1]["prompt"]
    assert "CHART CORRECTION" in feedback and "Profit" in feedback and "Revenue (number)" in feedback
    assert "DATA FACTS" in client.calls[2]["prompt"]
    assert not slide.is_placeholder and not slide.warnings


def test_a_chart_slide_without_any_chart_choice_falls_back_to_bullets():
    client = FakeClient.sequence(SlideContentDraft(), SlideContentDraft(), draft(*FINDINGS))
    slide = write(
        item("chart", 4, purpose="Show revenue"),
        client, data_files=[sales_source()]
    )
    assert slide.layout_type == "bullet_points" and slide.chart is None
    assert [b.text for b in slide.bullets] == [text for text, _ in FINDINGS]
    assert "LAYOUT: bullet_points" in client.calls[2]["prompt"] and "DATA FALLBACK" in client.calls[2]["prompt"]
    assert not slide.is_placeholder
    assert any("did not choose" in w for w in slide.warnings)


def test_a_table_retry_uses_only_columns_from_the_selected_workbook(tmp_path):
    sales = tmp_path / "sales_test.xlsx"
    years = tmp_path / "sales_regression.xlsx"
    pd.DataFrame({"Region": ["North"], "Product": ["Laptop"], "Revenue": [200000], "Units": [3]}).to_excel(
        sales, index=False, sheet_name="Sales",
    )
    pd.DataFrame({"Year": [2025], "Revenue": [220000]}).to_excel(years, index=False, sheet_name="Sales")
    bad = TableSpec(document_id=3, sheet="Sales", columns=["Year", "Region", "Revenue"])
    good = bad.model_copy(update={"columns": ["Region", "Revenue"]})
    client = FakeClient.sequence(
        draft(("North leads", ["S1"]), table=bad),
        draft(("North leads", ["S1"]), table=good),
        draft(("The table shows one row", ["D1"])),
    )
    slide = write(item("table", 4), client, data_files=[DataSource(3, sales.name, sales), DataSource(4, years.name, years)])
    client.assert_finished()
    prompt = client.calls[1]["prompt"]
    assert "TABLE CORRECTION" in prompt and "Column 'Year' not found" in prompt
    assert 'document_id=3, file "sales_test.xlsx"' in prompt
    assert 'document_id=4, file "sales_regression.xlsx"' in prompt
    assert slide.layout_type == "table" and slide.table.columns == ["Region", "Revenue"]
    assert slide.table.rows == [["North", 200000]] and not slide.warnings


def test_invalid_table_choice_and_unusable_fallback_mark_the_slide_as_a_placeholder():
    bad_table = TableSpec(document_id=SALES_DOCUMENT_ID, columns=["Year", "Revenue"])
    bad = draft(("Rows", ["S1"]), table=bad_table)
    purpose = "Show the sales table"
    echo = draft((purpose + ".", []))
    client = FakeClient.sequence(bad, bad, echo, echo)
    slide = write(item("table", 4, purpose=purpose), client, data_files=[sales_source()])
    assert "TABLE CORRECTION" in client.calls[1]["prompt"] and "Year" in client.calls[1]["prompt"]
    assert "DATA FALLBACK" in client.calls[2]["prompt"]
    assert slide.is_placeholder and slide.table is None and slide.bullets == []
    assert any("needs attention" in warning for warning in slide.warnings)


@pytest.mark.parametrize("layout", ["chart", "table"])
def test_a_data_slide_without_a_spreadsheet_falls_back_to_bullets(layout):
    client = FakeClient.sequence(draft(*FINDINGS))

    slide = write(item(layout, 4), client, data_files=[])

    assert slide.layout_type == "bullet_points"
    assert slide.chart is None
    assert slide.table is None

    prompt = client.calls[0]["prompt"]
    lines = prompt.splitlines()

    assert "LAYOUT: bullet_points" in lines

    # General instructions may mention DATA FILES,
    # but no spreadsheet catalog should be included.
    assert not any(line.startswith("DATA FILES (spreadsheets you may use") for line in lines)

    assert any("No spreadsheet" in warning for warning in slide.warnings)


def test_table_cells_come_from_the_file():
    spec = TableSpec(title="Rows", document_id=SALES_DOCUMENT_ID, columns=["Region", "Revenue"], max_rows=2)
    second = draft(("Two rows are shown", ["D1"]))  # DAT-06: the second answer, from the data facts
    slide = write(
        item("table", 5), FakeClient.sequence(draft(("Rows", ["S1"]), table=spec), second), data_files=[sales_source()]
    )
    assert slide.layout_type == "table" and slide.chart is None
    assert slide.table.columns == ["Region", "Revenue"]
    assert slide.table.rows == [["North", 120000], ["North", 80000]]


def test_a_chart_on_a_slide_that_is_not_a_chart_slide_is_ignored():
    spec = ChartSpec(
        chart_type="bar", title="x", document_id=SALES_DOCUMENT_ID, x_column="Region", y_columns=["Revenue"]
    )
    slide = write(
        item("bullet_points"), FakeClient.sequence(draft(*FINDINGS, chart=spec)), data_files=[sales_source()]
    )
    assert slide.chart is None and slide.table is None


# ---------------------------------------------------------------- failures


def test_a_failed_llm_call_gives_a_valid_placeholder_slide_instead_of_an_error():
    slide = write(item(purpose="Summarise the results"), FakeClient.sequence(LlmUnavailableError("Ollama is down")))
    assert slide.is_placeholder and slide.bullets == []
    assert slide.layout_type == "bullet_points"
    assert any("Ollama is down" in w for w in slide.warnings)


def test_a_failed_title_slide_stays_a_title_slide():
    slide = write(item("title", 1, "Sales Review 2025"), FakeClient.sequence(LlmUnavailableError("down")), chunks=[])
    assert slide.layout_type == "title" and slide.bullets == []


def test_if_the_retry_fails_the_first_draft_is_kept():
    client = FakeClient.sequence(draft(("First", ["S9", "S1"])), LlmUnavailableError("down"))
    slide = write(item(), client)
    assert slide.bullets[0].text == "First" and slide.bullets[0].source_ids == ["doc2-s2-a"]
    assert "S9" in client.calls[1]["prompt"] and "minimum 3" in client.calls[1]["prompt"]


def test_unexpected_errors_propagate_out_of_the_slide_writer():
    with pytest.raises(RuntimeError, match="unexpected bug"):
        write(item(), FakeClient.sequence(RuntimeError("unexpected bug")))


# ---------------------------------------------------------------- the whole deck


def test_the_deck_is_written_one_slide_at_a_time_in_slide_order_with_only_that_slides_sources(
    scripted_llm, monkeypatch,
):
    monkeypatch.setattr(settings, "presentation_slide_data_facts", False)
    outline = mock_outline()
    outline.slides.reverse()

    marks = {number: f"UNIQUE-TEXT-FOR-SLIDE-{number}" for number in range(1, 9)}

    def chunks_for(slide):
        chunks = mock_chunks(slide.slide_number)
        return [
            SourceChunk(
                chunk_id=f"c{slide.slide_number}",
                document_id=2,
                filename="r.pdf",
                text=marks[slide.slide_number] + (f"\n{chunks[0].text}" if chunks else ""),
            ),
            *chunks[1:],
        ]

    client = scripted_llm(*sample_drafts().values())
    progress = []

    deck = generate_presentation_content(
        outline,
        chunks_for_slide=chunks_for,
        data_files=[sales_source()],
        client=client,
        on_progress=lambda done, total: progress.append((done, total)),
    )

    assert [slide_number_of(call["prompt"]) for call in client.calls] == [1, 2, 3, 4, 5, 6, 7, 8]

    assert [slide.slide_number for slide in deck.slides] == [1, 2, 3, 4, 5, 6, 7, 8]
    assert [len(slide.bullets) for slide in deck.slides] == [0, 3, 2, 1, 1, 2, 0, 3]
    assert progress == [(n, 8) for n in range(1, 9)]

    for call in client.calls:
        number = slide_number_of(call["prompt"])
        assert marks[number] in call["prompt"]
        assert all(marks[other] not in call["prompt"] for other in marks if other != number)

    assert deck.presentation_title == "Sales Review 2025"
    assert deck.target_audience == "Management team"


def test_slides_with_the_same_layout_can_use_different_valid_counts():
    outline = PresentationOutlineResponse(
        presentation_title="Sales review", target_audience="Management team",
        slides=[item("title", 1), item(number=2), item(number=3)],
    )
    client = FakeClient.sequence(
        SlideContentDraft(subtitle="Sales results"),
        draft(*FINDINGS),
        draft(*FINDINGS, ("Phones missed the target", ["S2"]), ("The west had supply delays", ["S2"])),
    )
    deck = generate_presentation_content(outline, chunks_for_slide=lambda slide: mock_chunks(slide.slide_number), client=client)
    assert [len(slide.bullets) for slide in deck.slides] == [0, 3, 5]
    assert all(not slide.warnings for slide in deck.slides)
    client.assert_finished()


def test_one_failed_slide_does_not_lose_the_deck(scripted_llm):
    answers = sample_drafts()
    answers.update({3: LlmInvalidOutputError("bad json"), 4: draft(*FINDINGS), 5: draft(*FINDINGS)})
    client = scripted_llm(*answers.values())

    deck = generate_presentation_content(
        mock_outline(),
        chunks_for_slide=lambda slide: mock_chunks(slide.slide_number),
        client=client,
    )

    assert len(deck.slides) == 8

    # Exactly one call per slide, with no unexpected citation retries.
    assert [slide_number_of(call["prompt"]) for call in client.calls] == [1, 2, 3, 4, 5, 6, 7, 8]

    assert any("bad json" in warning for warning in deck.slides[2].warnings)
    assert any("placeholder slide" in warning for warning in deck.slides[2].warnings)

    # The other slides must survive without model-call failures.
    for index in (0, 1, 3, 4, 5, 6, 7):
        assert all("model call failed" not in warning for warning in deck.slides[index].warnings)


def test_the_finished_deck_is_valid_json_that_round_trips():
    _, deck = build_sample_deck()
    again = PresentationContent.model_validate_json(deck.model_dump_json())
    assert again == deck
    json.dumps(deck.model_dump())


def test_the_style_is_passed_to_the_model():
    client = FakeClient.sequence(draft(*FINDINGS))
    write(item(), client, style="playful")
    assert "STYLE: playful" in client.calls[0]["prompt"]


# ---------------------------------------------------------------- the samples the renderer tests start from


def test_sample_files_match_what_the_code_produces():
    outline, deck = build_sample_deck()
    saved_outline = (SAMPLES_DIR / "sample_outline.json").read_text(encoding="utf-8")
    saved_deck = (SAMPLES_DIR / "sample_deck.json").read_text(encoding="utf-8")
    assert PresentationOutlineResponse.model_validate_json(saved_outline) == outline
    assert PresentationContent.model_validate_json(saved_deck) == deck, (
        "The schema or the agent changed: run `python tests/presentations/slide_samples.py` to rewrite docs/samples/"
    )
    assert {s.layout_type for s in deck.slides} == set(SLIDE_LAYOUTS)  # the sample uses every layout


# ---------------------------------------------------------------- glue


def test_documents_become_data_sources_only_for_spreadsheets_that_exist(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    folder = settings.uploads_dir / "notebook_1"
    folder.mkdir(parents=True)
    pd.DataFrame({"a": [1]}).to_csv(folder / "one.csv", index=False)
    docs = [
        SimpleNamespace(id=1, filename="sales.csv", file_path="notebook_1/one.csv", file_type="csv"),
        SimpleNamespace(id=2, filename="gone.csv", file_path="notebook_1/gone.csv", file_type="csv"),
        SimpleNamespace(id=3, filename="notes.pdf", file_path="notebook_1/one.csv", file_type="pdf"),
    ]
    sources = sources_from_documents(docs)
    assert sources == [DataSource(document_id=1, filename="sales.csv", path=folder / "one.csv")]


class FakeResponse:
    def __init__(self, content):
        self._content = content

    def raise_for_status(self):
        pass

    def json(self):
        return {"message": {"content": self._content}}


def test_the_ollama_client_sends_the_new_options_and_keeps_its_old_defaults(monkeypatch):
    sent = []
    monkeypatch.setattr(
        ollama_client.requests, "post", lambda url, json, **kw: (sent.append(json), FakeResponse("{}"))[1]
    )
    client = ollama_client.OllamaJSONClient()

    client.generate_json("p", SlideContentDraft)
    assert sent[-1]["options"] == {"temperature": 0.3}  # unchanged for the outline step's callers

    client.generate_json("p", SlideContentDraft, temperature=0.1, num_ctx=8192)
    assert sent[-1]["options"] == {"temperature": 0.1, "num_ctx": 8192}
    assert sent[-1]["model"] == client.model_name  # (the default model name is not this test's business)


# ---- tolerance for the small mistakes a 7B model makes (found in a real Ollama run) ----


def test_draft_accepts_common_model_mistakes():
    draft = SlideContentDraft.model_validate(
        {
            "bullets": ["A plain string bullet", {"text": "A normal bullet", "source_ids": "S1"}],
            "speaker_notes": ["First sentence.", "Second sentence."],
            "chart": {
                "chart_type": "Bar Chart",
                "document_id": "1",
                "sheet": "null",
                "x_column": "Region",
                "y_columns": "Revenue",
                "aggregation": "total",
            },
        }
    )
    assert [b.text for b in draft.bullets] == ["A plain string bullet", "A normal bullet"]
    assert draft.bullets[1].source_ids == ["S1"]
    assert draft.speaker_notes == "First sentence. Second sentence."
    chart = draft.chart
    assert (chart.chart_type, chart.document_id, chart.sheet, chart.y_columns, chart.aggregation) == (
        "bar",
        1,
        None,
        ["Revenue"],
        "sum",
    )


def test_table_spec_accepts_string_columns_and_keeps_the_requested_row_count():
    spec = TableSpec.model_validate({"document_id": "1", "columns": "Region, Revenue", "max_rows": "500"})
    assert spec.columns == ["Region", "Revenue"] and spec.document_id == 1 and spec.max_rows == 500


def test_empty_chart_and_table_become_none():
    draft = SlideContentDraft.model_validate({"chart": {}, "table": "null"})
    assert draft.chart is None and draft.table is None


def test_client_error_message_keeps_the_real_reason(monkeypatch):
    class Bad:
        def raise_for_status(self):
            pass

        def json(self):
            return {"message": {"content": "this is not json"}}

    monkeypatch.setattr(ollama_client.requests, "post", lambda *a, **k: Bad())
    try:
        ollama_client.OllamaJSONClient().generate_json("x", SlideContentDraft)
    except RuntimeError as exc:
        assert "Last error:" in str(exc) and "JSONDecodeError" in str(exc)
    else:
        raise AssertionError("expected RuntimeError")


@pytest.mark.parametrize(
    "response",
    [
        "this is not JSON",
        '{"bullets": [{"text": 123}]}',
        LlmTimeoutError("Model timed out"),
    ],
    ids=["invalid-json", "invalid-schema", "timeout"],
)
def test_scripted_llm_failures_produce_placeholder_slides(scripted_llm, response):
    client = scripted_llm(response)

    slide = write(
        item(purpose="Summarise the results"),
        client,
    )

    assert len(client.calls) == 1
    assert slide.layout_type == "bullet_points"
    assert slide.is_placeholder and slide.bullets == []
    assert any("placeholder slide" in warning for warning in slide.warnings)
