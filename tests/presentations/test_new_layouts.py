"""Week 6 presentation edits: OUT-02 / OUT-03 / OUT-04 (comparison, conclusion, stat_highlight) and REN-02 / REN-03 / REN-04."""

import pytest
from pptx import Presentation as PptxPresentation
from pptx.util import Emu, Pt

from app.core.config import settings
from app.presentations.pptx import build_pptx
from app.presentations.pptx import helpers, planning
from app.presentations.pptx.constants import LABELS
from app.presentations.prompts.outline import LAYOUT_NOTES
from app.presentations.schemas.layouts import get_layout
from app.presentations.schemas.outline import SlideOutlineItem
from app.presentations.schemas.slide_content import (
    Bullet,
    ChartSpec,
    PresentationContent,
    SlideContent,
    SlideContentDraft,
    SourceChunk,
    StatItem,
)
from app.presentations.slide_content_agent import generate_slide_content
from tests.presentations.slide_samples import SALES_DOCUMENT_ID, FakeClient, mock_chunks, sales_source

# ---------------------------------------------------------------- helpers


def item(layout, number=2, title="T", purpose="P", **extra):
    return SlideOutlineItem(slide_number=number, title=title, purpose=purpose, layout_type=layout, **extra)


def bullets(*texts, ids=("S1",)):
    return [Bullet(text=text, source_ids=list(ids)) for text in texts]


def write(outline_item, *drafts, chunks=None, data_files=()):
    client = FakeClient.sequence(*drafts)
    slide = generate_slide_content(
        outline_item,
        presentation_title="Sales Review 2025",
        audience="Management team",
        chunks=mock_chunks(outline_item.slide_number) if chunks is None else chunks,
        data_files=data_files,
        client=client,
    )
    return slide, client


def stat(value, label="Revenue growth", note=None, ids=("S1",)):
    return StatItem(value=value, label=label, note=note, source_ids=list(ids))


def deck_of(*slides):
    return PresentationContent(presentation_title="Deck", target_audience="Team", slides=list(slides))


def title_slide():
    return SlideContent(slide_number=1, title="Deck", layout_type="title", subtitle="Sub")


def shapes_with_text(slide):
    return [shape for shape in slide.shapes if shape.has_text_frame and shape.text_frame.text.strip()]


def text_of(slide):
    """Every paragraph of every text box (a text box with three bullets gives three entries)."""
    return [p.text for shape in shapes_with_text(slide) for p in shape.text_frame.paragraphs if p.text.strip()]


def build(tmp_path, *slides, **kw):
    path = build_pptx(deck_of(title_slide(), *slides), tmp_path / "deck.pptx", include_sources_slide=False, **kw)
    return PptxPresentation(path)


def build_arabic(tmp_path, *slides):
    """A deck whose text is mostly Arabic is drawn right to left (the title slide is part of that text)."""
    opening = SlideContent(slide_number=1, title="مراجعة المبيعات", layout_type="title", subtitle="كيف كان الأداء")
    deck = PresentationContent(presentation_title="مراجعة المبيعات", target_audience="الإدارة", slides=[opening, *slides])
    return PptxPresentation(build_pptx(deck, tmp_path / "ar.pptx", include_sources_slide=False))


# ================================================================ OUT-02: comparison


def test_a_comparison_slide_keeps_both_side_titles_and_both_columns():
    draft = SlideContentDraft(
        left_title="Laptops", right_title="Phones",
        bullets=bullets("Grew 12 percent", "Led in the north"),
        right_bullets=bullets("Fell short", "Supply delays", ids=("S2",)),
    )
    slide, _ = write(item("comparison"), draft)
    assert slide.layout_type == "comparison"
    assert (slide.left_title, slide.right_title) == ("Laptops", "Phones")
    assert [b.text for b in slide.bullets] == ["Grew 12 percent", "Led in the north"]
    assert [b.text for b in slide.right_bullets] == ["Fell short", "Supply delays"]
    assert slide.warnings == []


def test_the_side_titles_planned_in_the_outline_are_used_when_the_model_leaves_them_out():
    draft = SlideContentDraft(bullets=bullets("A", "B"), right_bullets=bullets("C", "D"))
    slide, _ = write(item("comparison", left_title="Before", right_title="After"), draft)
    assert (slide.layout_type, slide.left_title, slide.right_title) == ("comparison", "Before", "After")


def test_a_comparison_without_side_titles_is_a_two_column_slide_and_loses_no_column():
    draft = SlideContentDraft(bullets=bullets("A", "B"), right_bullets=bullets("C", "D"), left_title="Only left")
    slide, _ = write(item("comparison"), draft)
    assert slide.layout_type == "two_columns"
    assert (slide.left_title, slide.right_title) == (None, None)
    assert len(slide.bullets) == len(slide.right_bullets) == 2
    assert any("no title for both sides" in w for w in slide.warnings)


def test_a_comparison_keeps_up_to_the_registry_limit_per_side_and_warns_about_unbalanced_sides():
    limit = get_layout("comparison").max_bullets
    draft = SlideContentDraft(
        left_title="L", right_title="R",
        bullets=bullets(*[f"left {i}" for i in range(limit + 2)]),
        right_bullets=bullets("right 1", "right 2"),
    )
    slide, _ = write(item("comparison"), draft, draft)
    assert len(slide.bullets) == limit and len(slide.right_bullets) == 2
    assert any(f"different numbers of points ({limit} and 2)" in w for w in slide.warnings)


def test_a_long_side_title_is_cut_between_words_and_the_cut_is_reported():
    long_title = "The new pricing model that we introduced last spring across every region"
    draft = SlideContentDraft(left_title=long_title, right_title="Old", bullets=bullets("A", "B"), right_bullets=bullets("C", "D"))
    slide, _ = write(item("comparison"), draft)
    limit = get_layout("comparison").max_side_title_chars
    assert len(slide.left_title) <= limit and slide.left_title.endswith("\u2026")
    assert long_title.startswith(slide.left_title[:-1].rstrip())
    assert any("shortened" in w for w in slide.warnings)


def test_the_comparison_prompt_asks_for_titles_and_aligned_sides():
    draft = SlideContentDraft(left_title="A", right_title="B", bullets=bullets("A1", "A2"), right_bullets=bullets("B1", "B2"))
    _, client = write(item("comparison"), draft)
    prompt = client.calls[0]["prompt"]
    assert '"left_title" and "right_title"' in prompt and "aligned" in prompt


# ================================================================ OUT-03: conclusion


def test_a_conclusion_keeps_takeaways_and_next_steps_within_the_registry_limits():
    spec = get_layout("conclusion")
    draft = SlideContentDraft(
        bullets=bullets(*[f"takeaway {i}" for i in range(spec.max_bullets + 2)]),
        next_steps=[Bullet(text=f"step {i}") for i in range(spec.max_next_steps + 2)],
    )
    slide, _ = write(item("conclusion", number=8), draft, draft)
    assert slide.layout_type == "conclusion"
    assert len(slide.bullets) == spec.max_bullets and len(slide.next_steps) == spec.max_next_steps
    assert slide.right_bullets == []


def test_the_conclusion_alias_and_the_old_closing_name_both_give_a_conclusion():
    for name in ("conclusion", "closing", "Conclusions"):
        slide, _ = write(item(name, number=8), SlideContentDraft(bullets=bullets("Done", "Reviewed")))
        assert slide.layout_type == "conclusion" and slide.warnings == []


def test_next_steps_may_cite_sources_but_a_next_step_or_takeaway_without_citation_is_not_a_warning():
    draft = SlideContentDraft(
        bullets=[Bullet(text="Growth continues")],  # no citation: a conclusion restates the deck
        next_steps=[Bullet(text="Fix the delays", source_ids=["S2", "S9"]), Bullet(text="Review next quarter")],
    )
    slide, _ = write(item("conclusion", number=8), draft, draft)  # S9 does not exist, so the model is asked once more
    assert [b.source_ids for b in slide.next_steps] == [["doc2-s8-b"], []]
    assert not any("no citation" in w for w in slide.warnings)


def test_a_conclusion_without_next_steps_is_valid():
    slide, _ = write(item("conclusion", number=8), SlideContentDraft(bullets=bullets("One", "Two")))
    assert slide.next_steps == [] and slide.warnings == []


# ================================================================ OUT-04: stat_highlight


def test_a_figure_that_appears_in_its_source_is_kept_with_the_real_chunk_id():
    slide, _ = write(item("stat_highlight"), SlideContentDraft(stats=[stat("12%", note="Led by laptops")]))
    assert slide.layout_type == "stat_highlight" and slide.warnings == []
    assert slide.stats == [StatItem(value="12%", label="Revenue growth", note="Led by laptops", source_ids=["doc2-s2-a"])]
    assert [c.source_id for c in slide.citations] == ["doc2-s2-a"]
    assert slide.bullets == [] and slide.chart is None and slide.table is None


@pytest.mark.parametrize(
    "bad, reason",
    [
        (stat("37%"), "its number is not in the source it cites"),  # invented
        (stat("12%", ids=()), "it cites no source"),
        (stat("12%", ids=("S7",)), "it cites no source"),  # an id that was never shown is removed first
        (stat("high"), "must contain a number"),
        (stat("12" * 11), "longer than"),
    ],
)
def test_a_figure_that_cannot_be_traced_to_a_source_is_dropped_and_the_slide_becomes_a_bullet_slide(bad, reason):
    client_drafts = [SlideContentDraft(stats=[bad])] * 2  # a second answer in case the bad id triggers a retry
    slide, _ = write(item("stat_highlight", purpose="Show the growth"), *client_drafts)
    assert slide.layout_type == "bullet_points" and slide.stats == []
    assert any(reason in w for w in slide.warnings) or reason == "it cites no source"
    assert any("No figure of the stat slide could be traced" in w for w in slide.warnings)


def test_only_the_traceable_figures_survive_and_at_most_the_registry_maximum_is_kept():
    drafts = SlideContentDraft(
        stats=[stat("12%"), stat("99%", label="Invented"), stat("2025", label="Year"), stat("12", label="a"),
               stat("12", label="b"), stat("12", label="c")]
    )
    slide, _ = write(item("stat_highlight"), drafts)
    assert [s.value for s in slide.stats] == ["12%", "2025", "12", "12"]  # the invented 99% is gone, the 5th is cut
    assert any('"99%" was dropped' in w for w in slide.warnings)
    assert any("Only the first 4 of 5 figures" in w for w in slide.warnings)


def test_a_long_label_or_note_is_shortened_at_a_word_boundary():
    spec = get_layout("stat_highlight")
    label = "Revenue growth of the whole company in the year " * 3
    slide, _ = write(item("stat_highlight"), SlideContentDraft(stats=[stat("12%", label=label)]))
    assert len(slide.stats[0].label) <= spec.max_stat_label_chars and slide.stats[0].label.endswith("\u2026")
    assert any("shortened" in w for w in slide.warnings)


def test_a_number_written_with_arabic_separators_in_the_source_matches_a_western_figure():
    chunk = SourceChunk(chunk_id="c1", document_id=2, filename="r.pdf", text="بلغت الإيرادات ٦٣٢٬٠٠٠ جنيه")
    slide, _ = write(item("stat_highlight"), SlideContentDraft(stats=[stat("632,000", label="الإيرادات")]), chunks=[chunk])
    assert slide.layout_type == "stat_highlight" and slide.stats[0].value == "632,000"


def test_a_stat_slide_may_take_its_figures_from_the_facts_of_the_spreadsheet_it_names():
    chart = ChartSpec(
        chart_type="bar", title="Revenue by region", document_id=SALES_DOCUMENT_ID,
        x_column="Region", y_columns=["Revenue"], aggregation="sum",
    )
    first = SlideContentDraft(chart=chart)  # the figures wait for the DATA FACTS
    second = SlideContentDraft(
        stats=[stat("632,000", label="Total revenue", ids=("D2",)), stat("200,000", label="Top region", ids=("D4",))]
    )
    slide, client = write(item("stat_highlight"), first, second, data_files=[sales_source()])
    assert slide.layout_type == "stat_highlight" and slide.warnings == []
    assert slide.chart is None  # the data was only used to compute facts; nothing is drawn from it
    assert [s.value for s in slide.stats] == ["632,000", "200,000"]
    assert [c.filename for c in slide.citations] == ["sample_sales.csv"] * 2
    assert all("632,000" in c.text or "200,000" in c.text for c in slide.citations)
    assert "DATA FACTS" in client.calls[1]["prompt"] and 'Write the figures ("stats")' in client.calls[1]["prompt"]


def test_a_figure_cannot_borrow_a_number_from_a_fact_it_does_not_cite():
    chart = ChartSpec(
        chart_type="bar", title="Revenue by region", document_id=SALES_DOCUMENT_ID,
        x_column="Region", y_columns=["Revenue"], aggregation="sum",
    )
    second = SlideContentDraft(stats=[stat("200,000", label="Total revenue", ids=("D2",))])  # 632,000 is D2
    slide, _ = write(item("stat_highlight"), SlideContentDraft(chart=chart), second, data_files=[sales_source()])
    assert slide.layout_type == "bullet_points"
    assert any("not in the source it cites" in w for w in slide.warnings)


def test_the_stat_prompt_only_offers_the_spreadsheet_route_when_a_spreadsheet_exists(monkeypatch):
    draft = SlideContentDraft(stats=[stat("12%")])
    _, without = write(item("stat_highlight"), draft)
    _, with_data = write(item("stat_highlight"), draft, data_files=[sales_source()])
    assert "To use figures from a spreadsheet" not in without.calls[0]["prompt"]
    assert "To use figures from a spreadsheet" in with_data.calls[0]["prompt"]
    monkeypatch.setattr(settings, "presentation_slide_data_facts", False)  # no facts, so the route cannot work
    _, off = write(item("stat_highlight"), draft, data_files=[sales_source()])
    assert "To use figures from a spreadsheet" not in off.calls[0]["prompt"]


def test_the_outline_prompt_explains_only_the_layouts_that_need_more_than_their_name():
    assert set(LAYOUT_NOTES) == {"comparison", "chart", "table", "stat_highlight", "conclusion"}


# ================================================================ REN-02: comparison


def comparison_slide(**kw):
    values = dict(
        slide_number=2, title="Before and after", layout_type="comparison", left_title="Before", right_title="After",
        bullets=bullets("Flat revenue", "Many discounts"), right_bullets=bullets("Growing revenue", "Fewer discounts"),
    )
    values.update(kw)
    return SlideContent(**values)


def test_a_comparison_slide_shows_both_titles_all_bullets_and_a_vs_badge(tmp_path):
    slide = build(tmp_path, comparison_slide()).slides[1]
    texts = text_of(slide)
    for expected in ("Before", "After", "Flat revenue", "Many discounts", "Growing revenue", "Fewer discounts", "VS"):
        assert expected in texts


def test_the_comparison_sides_are_equal_cards_and_the_first_side_is_on_the_left(tmp_path):
    slide = build(tmp_path, comparison_slide()).slides[1]
    left = next(s for s in shapes_with_text(slide) if s.text_frame.text == "Before")
    right = next(s for s in shapes_with_text(slide) if s.text_frame.text == "After")
    assert left.left < right.left and left.top == right.top and left.width == right.width


def test_in_a_right_to_left_deck_the_first_side_is_on_the_right_and_the_badge_says_versus(tmp_path):
    slide = comparison_slide(
        title="قبل وبعد", left_title="قبل", right_title="بعد",
        bullets=bullets("إيرادات ثابتة"), right_bullets=bullets("إيرادات متنامية"),
    )
    pres = build_arabic(tmp_path, slide)
    shapes = shapes_with_text(pres.slides[1])
    first = next(s for s in shapes if s.text_frame.text == "قبل")
    second = next(s for s in shapes if s.text_frame.text == "بعد")
    assert first.left > second.left
    assert LABELS["ar"]["vs"] in text_of(pres.slides[1])


def test_a_comparison_without_both_titles_is_drawn_as_two_columns_and_loses_no_bullet(tmp_path):
    slide = comparison_slide(right_title=None)
    assert planning._layout_of(slide) == "two_columns"
    texts = text_of(build(tmp_path, slide).slides[1])
    assert "Growing revenue" in texts and "VS" not in texts


def test_five_bullets_per_side_of_the_longest_allowed_length_stay_inside_the_slide(tmp_path):
    spec = get_layout("comparison")
    line = ("word " * spec.max_words_per_bullet).strip()[: spec.max_bullet_chars]
    slide = comparison_slide(bullets=bullets(*[line] * 5), right_bullets=bullets(*[line] * 5))
    assert_inside_slide(build(tmp_path, slide))


# ================================================================ REN-03: conclusion


def conclusion_slide(**kw):
    values = dict(
        slide_number=8, title="Conclusion", layout_type="conclusion",
        bullets=bullets("Growth is real", "North leads", "West needs a fix"),
        next_steps=[Bullet(text="Fix west supply"), Bullet(text="Extend offers")],
    )
    values.update(kw)
    return SlideContent(**values)


def test_a_conclusion_shows_takeaway_cards_and_a_next_steps_panel(tmp_path):
    texts = text_of(build(tmp_path, conclusion_slide()).slides[1])
    for expected in ("Growth is real", "North leads", "West needs a fix", "Next steps", "Fix west supply", "Extend offers"):
        assert expected in texts


def test_a_conclusion_without_next_steps_has_no_panel(tmp_path):
    texts = text_of(build(tmp_path, conclusion_slide(next_steps=[])).slides[1])
    assert "Next steps" not in texts and "Growth is real" in texts


def test_the_next_steps_label_is_arabic_in_an_arabic_deck(tmp_path):
    slide = conclusion_slide(title="الخلاصة", bullets=bullets("نمت الإيرادات"), next_steps=[Bullet(text="معالجة التوريد")])
    assert LABELS["ar"]["next_steps"] in text_of(build_arabic(tmp_path, slide).slides[1])


def test_the_last_bullet_slide_is_no_longer_guessed_to_be_the_conclusion():
    slides = [
        title_slide(),
        SlideContent(slide_number=2, title="Last", layout_type="bullet_points", bullets=bullets("x")),
    ]
    kinds = [p.kind for p in planning.plan_slides(deck_of(*slides), include_sources_slide=False)]
    assert kinds == ["title", "bullet_points"]


def test_a_conclusion_slide_stays_a_conclusion_wherever_it_is(tmp_path):
    kinds = [
        p.kind
        for p in planning.plan_slides(
            deck_of(title_slide(), conclusion_slide(slide_number=2),
                    SlideContent(slide_number=3, title="After", layout_type="bullet_points", bullets=bullets("x"))),
            include_sources_slide=False,
        )
    ]
    assert kinds == ["title", "conclusion", "bullet_points"]


def test_four_long_takeaways_and_three_next_steps_stay_inside_the_slide(tmp_path):
    spec = get_layout("conclusion")
    line = ("word " * spec.max_words_per_bullet).strip()[: spec.max_bullet_chars]
    slide = conclusion_slide(bullets=bullets(*[line] * 4), next_steps=[Bullet(text=line)] * 3)
    assert_inside_slide(build(tmp_path, slide))


# ================================================================ REN-04: stat_highlight


def stat_slide(*stats):
    return SlideContent(slide_number=3, title="Key figures", layout_type="stat_highlight", stats=list(stats))


def value_shape(slide, value):
    return next(s for s in shapes_with_text(slide) if s.text_frame.text == value)


def value_size(slide, value):
    return value_shape(slide, value).text_frame.paragraphs[0].runs[0].font.size.pt


def test_each_figure_shows_its_number_label_and_note(tmp_path):
    slide = build(tmp_path, stat_slide(stat("632,000", "Total revenue", "All regions"), stat("12%", "Growth"))).slides[1]
    for expected in ("632,000", "Total revenue", "All regions", "12%", "Growth"):
        assert expected in text_of(slide)


def test_cards_are_equal_in_width_and_ordered_left_to_right(tmp_path):
    slide = build(tmp_path, stat_slide(*[stat(f"{n}%", f"L{n}") for n in (1, 2, 3, 4)])).slides[1]
    boxes = [value_shape(slide, f"{n}%") for n in (1, 2, 3, 4)]
    assert [b.left for b in boxes] == sorted(b.left for b in boxes)
    assert len({b.width for b in boxes}) == 1


def test_in_a_right_to_left_deck_the_first_figure_is_on_the_right(tmp_path):
    slide = build_arabic(tmp_path, stat_slide(stat("1%", "الأول"), stat("2%", "الثاني"))).slides[1]
    assert value_shape(slide, "1%").left > value_shape(slide, "2%").left


def test_a_short_number_is_big_and_a_long_number_shrinks_so_that_it_fits_its_card(tmp_path):
    long_value = "1,234,567,890,123,456"
    slide = build(tmp_path, stat_slide(stat("12%"), stat("632,000"), stat("31.6%"), stat(long_value))).slides[1]
    assert value_size(slide, "12%") > value_size(slide, long_value)
    shape = value_shape(slide, long_value)
    width_in = shape.width / 914400
    assert helpers._text_width_in(long_value, value_size(slide, long_value), bold=True) <= width_in
    assert shape.text_frame.word_wrap is False  # a number is never broken across two lines


def test_the_longest_value_the_registry_allows_fits_the_narrowest_card(tmp_path):
    spec = get_layout("stat_highlight")
    value = "9" * (spec.max_stat_value_chars - 4) + ",000" if spec.max_stat_value_chars > 4 else "9" * spec.max_stat_value_chars
    value = value[: spec.max_stat_value_chars]
    slide = build(tmp_path, stat_slide(*[stat(value, f"label {i}") for i in range(4)])).slides[1]
    shape = next(s for s in shapes_with_text(slide) if s.text_frame.text == value)
    size = shape.text_frame.paragraphs[0].runs[0].font.size.pt
    assert helpers._text_width_in(value, size, bold=True) <= shape.width / 914400
    assert size >= 14


def test_one_to_four_figures_stay_inside_the_slide_in_every_theme(tmp_path):
    for theme in ("classic", "modern", "warm"):
        for count in (1, 2, 3, 4):
            stats = [stat(f"{1000 * n:,}", "A label that wraps onto two lines", "A short note") for n in range(1, count + 1)]
            path = build_pptx(deck_of(title_slide(), stat_slide(*stats)), tmp_path / f"{theme}{count}.pptx", theme=theme)
            assert_inside_slide(PptxPresentation(path))


# ================================================================ the whole sample deck, every theme, both directions


@pytest.mark.parametrize("theme", ["classic", "modern", "warm"])
def test_the_sample_deck_with_every_layout_stays_inside_the_slide(tmp_path, sample_deck, theme):
    path = build_pptx(sample_deck, tmp_path / "all.pptx", theme=theme)
    assert_inside_slide(PptxPresentation(path))


def test_the_fit_helpers_shrink_text_until_it_fits_and_never_go_below_the_minimum():
    texts = ["word " * 14] * 5
    big = helpers._fit_size(texts, 5.0, 4.0, base=22, minimum=12)
    small = helpers._fit_size(texts, 2.0, 1.0, base=22, minimum=12)
    assert 12 <= small <= big <= 22 and small == 12
    assert helpers._fit_number_size("1" * 40, 2.0, base=54, minimum=14) == 14
    assert helpers._fit_number_size("12%", 2.0, base=54, minimum=14) == 54


def assert_inside_slide(pres):
    width, height = pres.slide_width, pres.slide_height
    for number, slide in enumerate(pres.slides, start=1):
        for shape in slide.shapes:
            if shape.left is None:
                continue
            assert shape.left >= 0 and shape.top >= 0, (number, shape.shape_type, shape.left, shape.top)
            assert shape.left + shape.width <= width + 10, (number, shape.shape_type, "right edge")
            assert shape.top + shape.height <= height + 10, (number, shape.shape_type, "bottom edge")
