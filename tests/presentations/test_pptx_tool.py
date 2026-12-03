import pytest
from pptx import Presentation as PptxPresentation

from app.presentations.data import DataSource, build_table_data, check_chart, limits
from app.presentations.pptx import build_pptx
from app.presentations.schemas.slide_content import SLIDE_LAYOUTS, ChartSpec, SlideContent, TableData, TableSpec


@pytest.mark.parametrize("theme", ["classic", "modern", "warm"])
@pytest.mark.parametrize("include_sources", [False, True])
def test_build_pptx_preserves_layouts_titles_and_notes(tmp_path, sample_deck, theme, include_sources):
    # Ensure the sample really covers every public layout.
    assert len(sample_deck.slides) == len(SLIDE_LAYOUTS)
    assert {slide.layout_type for slide in sample_deck.slides} == set(SLIDE_LAYOUTS)

    path = tmp_path / "presentation.pptx"

    build_pptx(
        sample_deck,
        path,
        theme=theme,
        include_sources_slide=include_sources,
    )

    assert path.is_file()
    reopened = PptxPresentation(path)

    # This sample contains sources, so enabling the option adds one slide.
    expected_count = len(sample_deck.slides) + int(include_sources)
    assert len(reopened.slides) == expected_count

    for expected, actual in zip(sample_deck.slides, reopened.slides):
        assert actual.shapes.title.text == expected.title
        assert actual.notes_slide.notes_text_frame.text == expected.speaker_notes

        if expected.layout_type == "chart":
            chart = next(shape.chart for shape in actual.shapes if shape.has_chart)
            assert [category.label for category in chart.plots[0].categories] == (expected.chart.categories)
            assert [series.name for series in chart.series] == [series.name for series in expected.chart.series]
            for actual_series, expected_series in zip(chart.series, expected.chart.series):
                assert list(actual_series.values) == expected_series.values

        if expected.layout_type == "table":
            table = next(shape.table for shape in actual.shapes if shape.has_table)
            assert len(table.rows) == len(expected.table.rows) + 1
            assert len(table.columns) == len(expected.table.columns)
            assert [table.cell(0, index).text for index in range(len(table.columns))] == expected.table.columns

    if include_sources:
        assert reopened.slides[-1].shapes.title.text == "Sources"


def test_final_bullet_slide_keeps_title_and_notes(tmp_path, sample_deck):
    # REN-03: a bullet slide stays a bullet slide even when it is the last one; the deck already ends with a conclusion.
    sample_deck.slides.append(
        SlideContent(
            slide_number=9,
            title="Appendix",
            layout_type="bullet_points",
            bullets=[{"text": "Focus on the strongest regions."}],
            speaker_notes="Summarize the recommended next steps.",
        )
    )

    path = tmp_path / "closing.pptx"
    build_pptx(sample_deck, path, include_sources_slide=False)

    reopened = PptxPresentation(path)

    assert len(reopened.slides) == len(sample_deck.slides)
    assert reopened.slides[-1].shapes.title.text == "Appendix"
    assert reopened.slides[-1].notes_slide.notes_text_frame.text == ("Summarize the recommended next steps.")


def test_table_rendering_preserves_identifiers_and_formats_values_by_column(tmp_path, sample_deck):
    csv = tmp_path / "metrics.csv"
    csv.write_text("Year,ID,Product code,Revenue USD,Growth %,Date\n2023,12345,00123,1500,0.125,2023-02-01\n", encoding="utf-8")
    columns = ["Year", "ID", "Product code", "Revenue USD", "Growth %", "Date"]
    data = build_table_data(TableSpec(document_id=1, columns=columns), [DataSource(1, csv.name, csv)])
    assert data.column_formats == ["year", "id", "id", "currency", "percent", "date"]
    assert data.rows[0][2] == "00123"
    at = next(i for i, slide in enumerate(sample_deck.slides) if slide.layout_type == "table")
    sample_deck.slides[at].table = data

    path = build_pptx(sample_deck, tmp_path / "metrics.pptx", include_sources_slide=False)
    rendered = next(shape.table for shape in PptxPresentation(path).slides[at].shapes if shape.has_table)
    assert [rendered.cell(1, index).text for index in range(len(columns))] == [
        "2023", "12345", "00123", "1,500.00", "12.5%", "2023-02-01",
    ]


def test_legacy_table_without_column_formats_still_renders_years_and_ids_without_grouping(tmp_path, sample_deck):
    at = next(i for i, slide in enumerate(sample_deck.slides) if slide.layout_type == "table")
    sample_deck.slides[at].table = TableData(
        title="Records", columns=["Year", "ID", "Phone", "Sales"], rows=[[2023, 12345, 54321, 2000]], source="legacy",
    )
    path = build_pptx(sample_deck, tmp_path / "legacy.pptx", include_sources_slide=False)
    rendered = next(shape.table for shape in PptxPresentation(path).slides[at].shapes if shape.has_table)
    assert [rendered.cell(1, index).text for index in range(4)] == ["2023", "12345", "54321", "2,000"]


def test_reduced_chart_titles_and_grouped_pie_values_survive_pptx_export(tmp_path, sample_deck, monkeypatch):
    monkeypatch.setattr(limits, "MAX_BAR_CATEGORIES", 3)
    monkeypatch.setattr(limits, "MAX_PIE_SLICES", 3)
    csv = tmp_path / "sales.csv"
    csv.write_text("Region,Sales\nA,10\nB,20\nC,30\nD,40\n", encoding="utf-8")
    slide = next(slide for slide in sample_deck.slides if slide.layout_type == "chart")
    for chart_type in ("bar", "pie"):
        spec = ChartSpec(chart_type=chart_type, title="Sales", document_id=1, x_column="Region", y_columns=["Sales"])
        slide.chart = check_chart(spec, [DataSource(1, csv.name, csv)]).data
        path = build_pptx(sample_deck, tmp_path / f"{chart_type}.pptx", include_sources_slide=False)
        rendered = next(shape.chart for shape in PptxPresentation(path).slides[slide.slide_number - 1].shapes if shape.has_chart)
        if chart_type == "bar":
            assert rendered.chart_title.text_frame.text == "Sales (Top 3 of 4)"
        else:
            assert [category.label for category in rendered.plots[0].categories] == ["D", "C", "Other"]
            assert list(rendered.series[0].values) == [40, 30, 30]
            assert rendered.plots[0].data_labels.show_percentage
