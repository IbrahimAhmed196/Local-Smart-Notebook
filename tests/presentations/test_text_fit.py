"""REN-05: text is measured from font metrics, the largest size that fits is chosen, and a box that cannot hold its text
even at the smallest size is reported as a warning (and not drawn silently outside its box)."""

import pytest
from pptx import Presentation as PptxPresentation
from pptx.util import Pt

from app.presentations.pptx import build_pptx, textfit
from app.presentations.pptx.constants import BODY_H, BODY_TOP, SLIDE_H, SLIDE_W
from app.presentations.schemas.layouts import LAYOUTS
from app.presentations.schemas.slide_content import (
    Bullet,
    PresentationContent,
    SlideContent,
    StatItem,
    TableData,
)

PROSE = (
    "international quarterly performance improvement across regional operations and supply logistics "
    "with steady growth in customers products and markets"
)
ARABIC = "تحسن الأداء الفصلي في العمليات الإقليمية وسلاسل الإمداد مع نمو مستمر في العملاء والمنتجات والأسواق"


def prose(chars, text=PROSE):
    return (" ".join([text] * (chars // len(text) + 1)))[:chars].rstrip()


# ----------------------------------------------------------------------------------------------------- measuring


def test_widths_come_from_real_font_metrics():
    # Calibri advance widths (per 1000 em): space 226, H 623, i 229.
    assert textfit._advance(" ", "calibri", False) == 226
    assert textfit._advance("H", "calibri", False) == 623
    assert textfit._advance("i", "calibri", False) == 229
    assert textfit.text_width_in("Hi", 72, "Calibri") == pytest.approx((623 + 229) / 1000)


def test_bold_is_wider_a_bigger_size_is_wider_and_an_unknown_font_is_not_narrower_than_calibri():
    text = "Quarterly performance"
    assert textfit.text_width_in(text, 20, "Calibri", bold=True) > textfit.text_width_in(text, 20, "Calibri")
    assert textfit.text_width_in(text, 30) == pytest.approx(textfit.text_width_in(text, 20) * 1.5)
    assert textfit.text_width_in(text, 20, "Some Unknown Font") >= textfit.text_width_in(text, 20, "Calibri")
    assert textfit.text_width_in(text, 20, "Georgia") > textfit.text_width_in(text, 20, "Calibri")


def test_arabic_letters_are_measured_and_diacritics_take_no_room():
    assert textfit.text_width_in(ARABIC, 20) > 0
    base = "العربية"
    assert textfit.text_width_in(base + "\u064e", 20) == textfit.text_width_in(base, 20)
    assert textfit.wrapped_lines(ARABIC * 3, 24, 4.0) > textfit.wrapped_lines(ARABIC, 24, 4.0) >= 1


def test_wrapping_breaks_at_spaces_and_counts_more_lines_in_a_narrower_box():
    text = prose(200)
    wide, narrow = textfit.wrapped_lines(text, 20, 10.0), textfit.wrapped_lines(text, 20, 3.0)
    assert 1 <= wide < narrow
    assert textfit.wrapped_lines("short", 20, 10.0) == 1
    assert textfit.wrapped_lines("", 20, 10.0) == 1  # an empty paragraph still takes one line
    assert textfit.wrapped_lines("x" * 200, 20, 2.0) > 1  # a word wider than the box is broken, like PowerPoint does


def test_the_wrap_estimate_is_never_below_a_known_one_line_fit():
    # 'Hello world' at 24 pt is about 1.6 in wide in Calibri: it must fit one line of 2.5 in and not one of 1.0 in.
    assert textfit.wrapped_lines("Hello world", 24, 2.5) == 1
    assert textfit.wrapped_lines("Hello world", 24, 1.0) == 2


# -------------------------------------------------------------------------------------------------------- fitting


def test_fit_text_picks_the_largest_size_that_fits_and_shrinks_as_the_box_shrinks():
    texts = [prose(72)] * 5
    roomy = textfit.fit_text(texts, 11.8, 4.85, base=24, minimum=14, bullet=True)
    tight = textfit.fit_text(texts, 4.5, 4.85, base=24, minimum=14, bullet=True)
    assert roomy.fits and tight.size < roomy.size <= 24
    for result, width in ((roomy, 11.8), (tight, 4.5)):
        w, h = textfit.available(width, 4.85, bullet=True)
        assert result.height_in <= h
        if result.size < 24:  # one point bigger must not fit, or the size was not the largest
            bigger = textfit.paragraphs_height_in(texts, result.size + 1, w, space_after=12)[1]
            assert bigger > h


def test_fit_text_never_goes_below_the_minimum_and_says_when_it_does_not_fit():
    result = textfit.fit_text([prose(400)] * 5, 3.0, 1.0, base=24, minimum=14)
    assert result.size == 14 and result.fits is False
    assert textfit.fit_text(["Hi"], 3.0, 1.0, base=24, minimum=14).size == 24


def test_the_insets_and_the_bullet_indent_take_room_from_the_text():
    plain = textfit.available(5.0, 2.0)
    assert plain == (pytest.approx(5.0 - 0.2), pytest.approx(2.0 - 0.1))
    assert textfit.available(5.0, 2.0, bullet=True)[0] == pytest.approx(plain[0] - textfit.BULLET_INDENT)
    assert textfit.available(5.0, 2.0, inset=False) == (5.0, 2.0)


def test_a_number_shrinks_until_it_fits_one_line_and_a_short_one_keeps_its_size():
    assert textfit.fit_number_size("12%", 2.5, base=54, minimum=14).size == 54
    long = textfit.fit_number_size("1,234,567,890,123,456", 2.5, base=54, minimum=14)
    assert 14 <= long.size < 54 and long.fits
    assert textfit.fit_number_size("9" * 60, 2.5, base=54, minimum=14).fits is False


def test_truncate_to_width_cuts_with_an_ellipsis_and_leaves_a_short_text_alone():
    assert textfit.truncate_to_width("Sources: a.pdf", 11, 10.0) == "Sources: a.pdf"
    cut = textfit.truncate_to_width(prose(300), 11, 5.0)
    assert cut.endswith("...") and textfit.text_width_in(cut, 11) <= 5.0


# ------------------------------------------------------- the worst case of every layout stays inside its boxes


def worst_case_slide(spec, text=PROSE):
    """A slide with every field at the limit the layout registry allows (GEN-02)."""
    n = spec.max_bullets or 0

    def bullets(count, chars):
        return [Bullet(text=prose(chars, text)) for _ in range(count)]

    kwargs = dict(slide_number=2, title=prose(spec.max_title_chars or 68, text), layout_type=spec.name)
    if spec.name == "title":
        return SlideContent(**{**kwargs, "slide_number": 1, "subtitle": prose(spec.max_subtitle_chars, text)})
    if spec.name == "two_columns":
        return SlideContent(**kwargs, bullets=bullets(n, spec.max_bullet_chars), right_bullets=bullets(n, spec.max_bullet_chars))
    if spec.name == "comparison":
        return SlideContent(
            **kwargs,
            left_title=prose(spec.max_side_title_chars, text),
            right_title=prose(spec.max_side_title_chars, text),
            bullets=bullets(n, spec.max_bullet_chars),
            right_bullets=bullets(n, spec.max_bullet_chars),
        )
    if spec.name == "conclusion":
        return SlideContent(**kwargs, bullets=bullets(n, spec.max_bullet_chars), next_steps=bullets(spec.max_next_steps, spec.max_bullet_chars))
    if spec.name == "stat_highlight":
        stats = [
            StatItem(
                value="EGP 1,234,567,890.12"[: spec.max_stat_value_chars],  # a realistic value that is as long as the registry allows
                label=prose(spec.max_stat_label_chars, text),
                note=prose(spec.max_stat_note_chars, text),
            )
            for _ in range(spec.max_stats)
        ]
        return SlideContent(**kwargs, stats=stats)
    if spec.name == "table":
        table = TableData(
            title=prose(60, text),
            columns=["Region", "Revenue", "Share", "Growth"],
            rows=[["Cairo", "1,234,567", "12.5%", "3.2%"] for _ in range(8)],
            source="sales.csv",
        )
        return SlideContent(**kwargs, table=table, bullets=bullets(n, spec.max_bullet_chars))
    if spec.name == "chart":
        return None  # the chart is drawn by the chart library; its bullets are checked with the bullet layouts
    return SlideContent(**kwargs, bullets=bullets(n, spec.max_bullet_chars))


def text_shapes(slide):
    for shape in slide.shapes:
        if shape.has_text_frame and shape.text_frame.text.strip():
            yield shape


def assert_text_fits_its_box(prs, skip_slides=()):
    """Recompute, from the finished file, the height every text shape needs at the size it was drawn in."""
    for number, slide in enumerate(prs.slides, start=1):
        if number in skip_slides:
            continue
        for shape in text_shapes(slide):
            frame = shape.text_frame
            paragraphs = [p for p in frame.paragraphs if p.runs]
            size = min(r.font.size.pt for p in paragraphs for r in p.runs)
            font = paragraphs[0].runs[0].font.name
            bold = bool(paragraphs[0].runs[0].font.bold)
            bullet = any(p._p.pPr is not None and p._p.pPr.find(
                "{http://schemas.openxmlformats.org/drawingml/2006/main}buChar") is not None for p in paragraphs)
            width, height = shape.width / 914400, shape.height / 914400
            if not frame.word_wrap:  # a big number: one line, checked by width
                inset = frame.margin_left / 914400 + frame.margin_right / 914400
                assert textfit.text_width_in(frame.text, size, font, bold) <= width - inset, (number, frame.text)
                continue
            w, h = textfit.available(width, height, bullet=bullet)
            texts = [p.text for p in paragraphs]
            space = max((p.space_after.pt if p.space_after is not None else 0) for p in paragraphs)
            _, needed = textfit.paragraphs_height_in(texts, size, w, font=font, bold=bold, space_after=space)
            assert needed <= h + 0.02, f"slide {number}: '{frame.text[:40]}' needs {needed:.2f} in but its box has {h:.2f} in"
            assert shape.top / 914400 + height <= SLIDE_H + 0.01 and shape.left / 914400 + width <= SLIDE_W + 0.01


@pytest.mark.parametrize("theme", ["classic", "modern", "warm"])
@pytest.mark.parametrize("spec", [s for s in LAYOUTS if s.name != "chart"], ids=lambda s: s.name)
def test_ordinary_text_at_the_registry_limits_fits_every_layout_without_a_warning(tmp_path, spec, theme):
    slide = worst_case_slide(spec)
    slides = [slide] if spec.name == "title" else [worst_case_slide(next(s for s in LAYOUTS if s.name == "title")), slide]
    deck = PresentationContent(presentation_title="Deck", target_audience="Team", slides=slides)
    warnings = []
    path = build_pptx(deck, tmp_path / "w.pptx", theme=theme, warnings=warnings, include_sources_slide=False)
    assert warnings == []
    assert_text_fits_its_box(PptxPresentation(path))


@pytest.mark.parametrize("spec", [s for s in LAYOUTS if s.name not in ("chart", "table")], ids=lambda s: s.name)
def test_arabic_text_at_the_registry_limits_fits_too(tmp_path, spec):
    slide = worst_case_slide(spec, text=ARABIC)
    slides = [slide] if spec.name == "title" else [worst_case_slide(next(s for s in LAYOUTS if s.name == "title"), ARABIC), slide]
    warnings = []
    path = build_pptx(
        PresentationContent(presentation_title="عرض", target_audience="فريق", slides=slides),
        tmp_path / "ar.pptx",
        warnings=warnings,
        include_sources_slide=False,
    )
    assert warnings == []
    assert_text_fits_its_box(PptxPresentation(path))


def test_the_slide_title_shrinks_with_its_length_and_never_below_20_pt(tmp_path):
    def title_size(text):
        deck = PresentationContent(
            presentation_title="Deck",
            target_audience="Team",
            slides=[
                SlideContent(slide_number=1, title="Deck", layout_type="title"),
                SlideContent(slide_number=2, title=text, layout_type="bullet_points", bullets=[Bullet(text="x")]),
            ],
        )
        slide = PptxPresentation(build_pptx(deck, tmp_path / "t.pptx", include_sources_slide=False)).slides[1]
        return slide.shapes.title.text_frame.paragraphs[0].runs[0].font.size.pt

    assert title_size("Short title") == 34
    assert 20 <= title_size(prose(68)) < 34
    assert title_size(prose(400)) == 20


# ---------------------------------------------------------------------------------- warnings when nothing can fit


def deck_with(slide):
    return PresentationContent(
        presentation_title="Deck",
        target_audience="Team",
        slides=[SlideContent(slide_number=1, title="Deck", layout_type="title"), slide],
    )


def test_text_that_cannot_fit_even_at_the_minimum_adds_a_warning_and_the_deck_is_still_built(tmp_path):
    slide = SlideContent(
        slide_number=2,
        title="Too much",
        layout_type="bullet_points",
        bullets=[Bullet(text=prose(600)) for _ in range(8)],
    )
    warnings = []
    path = build_pptx(deck_with(slide), tmp_path / "x.pptx", warnings=warnings, include_sources_slide=False)
    assert path.exists()
    assert len(warnings) == 1 and warnings[0].startswith("Slide 2:") and "14 pt" in warnings[0]
    size = PptxPresentation(path).slides[1].shapes[-1].text_frame.paragraphs[0].runs[0].font.size
    assert size == Pt(14)  # as small as allowed, never smaller


def test_a_figure_that_is_too_wide_for_its_card_warns(tmp_path):
    slide = SlideContent(
        slide_number=2, title="Figures", layout_type="stat_highlight", stats=[StatItem(value="9" * 80, label="Huge")] * 4
    )
    warnings = []
    build_pptx(deck_with(slide), tmp_path / "s.pptx", warnings=warnings, include_sources_slide=False)
    assert any("too wide for its card" in w for w in warnings)


def test_every_warning_names_its_slide_and_no_warning_is_repeated(tmp_path):
    slide = SlideContent(
        slide_number=2,
        title="Too much",
        layout_type="two_columns",
        bullets=[Bullet(text=prose(600)) for _ in range(8)],
        right_bullets=[Bullet(text=prose(600)) for _ in range(8)],
    )
    warnings = []
    build_pptx(deck_with(slide), tmp_path / "d.pptx", warnings=warnings, include_sources_slide=False)
    assert warnings and all(w.startswith("Slide 2:") for w in warnings)
    assert len(warnings) == len(set(warnings))


# ----------------------------------------------------------------------------------------------- the table


def table_slide(rows, cell, columns=("Region", "Revenue", "Share", "Notes")):
    table = TableData(
        title="Table", columns=list(columns), rows=[[cell, "1,234", "12%", cell][: len(columns)] for _ in range(rows)], source="a.csv"
    )
    return SlideContent(slide_number=2, title="Table", layout_type="table", table=table)


def table_of(path):
    slide = PptxPresentation(path).slides[1]
    return next(s for s in slide.shapes if s.has_table)


def test_a_table_with_wrapping_cells_shrinks_its_text_so_that_it_stays_on_the_slide(tmp_path):
    warnings = []
    path = build_pptx(deck_with(table_slide(8, prose(34))), tmp_path / "t.pptx", warnings=warnings, include_sources_slide=False)
    frame = table_of(path)
    assert frame.top / 914400 + frame.height / 914400 <= BODY_TOP + BODY_H + 0.01
    short = table_of(build_pptx(deck_with(table_slide(8, "ok")), tmp_path / "s.pptx", include_sources_slide=False))
    size = lambda f: f.table.cell(1, 0).text_frame.paragraphs[0].runs[0].font.size.pt  # noqa: E731
    assert size(frame) < size(short) == 14


def test_a_roomy_table_keeps_the_old_row_height_and_font(tmp_path):
    frame = table_of(build_pptx(deck_with(table_slide(5, "ok")), tmp_path / "r.pptx", include_sources_slide=False))
    assert frame.table.rows[1].height / 914400 == pytest.approx(0.55, abs=0.01)
    assert frame.table.cell(1, 0).text_frame.paragraphs[0].runs[0].font.size == Pt(14)


def test_a_table_that_cannot_fit_warns(tmp_path):
    warnings = []
    build_pptx(deck_with(table_slide(8, prose(400))), tmp_path / "w.pptx", warnings=warnings, include_sources_slide=False)
    assert any("table does not fit" in w for w in warnings)


# --------------------------------------------------------------------------------------------------- the footer


def test_a_long_sources_footer_stays_on_one_line_and_inside_the_slide(tmp_path):
    from app.presentations.schemas.slide_content import Citation

    citations = [Citation(source_id=f"S{i}", document_id=i, filename=f"a_rather_long_report_name_{i}.pdf", page=i + 1) for i in range(12)]
    slide = SlideContent(slide_number=2, title="T", layout_type="bullet_points", bullets=[Bullet(text="x")], citations=citations)
    prs = PptxPresentation(build_pptx(deck_with(slide), tmp_path / "f.pptx", include_sources_slide=False))
    footer = next(s for s in text_shapes(prs.slides[1]) if s.text_frame.text.startswith("Sources"))
    run = footer.text_frame.paragraphs[0].runs[0]
    assert 9 <= run.font.size.pt <= 11
    assert textfit.text_width_in(footer.text_frame.text, run.font.size.pt, "Calibri") <= footer.width / 914400
