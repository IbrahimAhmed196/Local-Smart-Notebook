"""Week 6 presentation edits (ARC-06): one layout registry that the schema, prompt, agent and renderer all read."""

import dataclasses

import pytest

from app.presentations.pptx import planning, registry
from app.presentations.prompts import slide_content as prompt_module
from app.presentations.prompts.slide_content import LAYOUT_RULES, build_slide_prompt
from app.presentations.schemas import layouts
from app.presentations.schemas.layouts import (
    DATA_LAYOUTS,
    LAYOUTS,
    SLIDE_LAYOUTS,
    find_layout,
    get_layout,
)
from app.presentations.schemas.slide_content import Bullet, SlideContent, SlideContentDraft
from app.presentations.schemas.outline import SlideOutlineItem
from app.presentations.slide_content_agent import _normalise_layout, generate_slide_content
from tests.presentations.slide_samples import FakeClient, mock_chunks

# ---------------------------------------------------------------- the registry itself


def test_the_registry_defines_the_layouts_the_rest_of_the_app_already_used():
    assert SLIDE_LAYOUTS == (
        "title", "bullet_points", "two_columns", "comparison", "chart", "table", "stat_highlight", "conclusion",
    )
    assert DATA_LAYOUTS == ("chart", "table")
    assert [spec.name for spec in LAYOUTS] == list(SLIDE_LAYOUTS)  # OUT-02/03/04: every layout is selectable now


def test_a_name_or_alias_used_twice_is_refused(monkeypatch):
    new_alias_clash = layouts.LayoutSpec("timeline", aliases=("bullets",))  # 'bullets' already means bullet_points
    monkeypatch.setattr(layouts, "LAYOUTS", (*LAYOUTS, new_alias_clash))
    with pytest.raises(ValueError, match="'bullets' is used twice"):
        layouts._build_lookup()

    new_name_clash = layouts.LayoutSpec("table")
    monkeypatch.setattr(layouts, "LAYOUTS", (*LAYOUTS, new_name_clash))
    with pytest.raises(ValueError, match="'table' is used twice"):
        layouts._build_lookup()


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("bullet_points", "bullet_points"),
        ("Bullets", "bullet_points"),
        ("two column", "two_columns"),
        ("TWO-COLUMNS", "two_columns"),
        ("comparison", "comparison"),
        ("Conclusion", "conclusion"),
        ("closing", "conclusion"),
        ("Key Figures", "stat_highlight"),
        ("chart", "chart"),
    ],
)
def test_names_and_aliases_find_the_layout_whatever_the_spelling(raw, expected):
    assert find_layout(raw).name == expected


@pytest.mark.parametrize("raw", ["timeline", "", None, "  "])
def test_an_unknown_name_finds_nothing(raw):
    assert find_layout(raw) is None


def test_selectable_only_hides_a_layout_that_only_the_renderer_may_choose(monkeypatch):
    hidden = dataclasses.replace(get_layout("conclusion"), selectable=False)
    monkeypatch.setattr(layouts, "_LOOKUP", {**layouts._LOOKUP, "conclusion": hidden})
    assert find_layout("conclusion").name == "conclusion"
    assert find_layout("conclusion", selectable_only=True) is None
    assert find_layout("bullets", selectable_only=True).name == "bullet_points"


def test_get_layout_wants_the_exact_name():
    assert get_layout("two_columns").columns == 2
    for bad in ("bullets", "nope"):  # an alias is not a name
        with pytest.raises(KeyError):
            get_layout(bad)


def test_only_chart_and_table_need_a_spreadsheet():
    assert [spec.name for spec in LAYOUTS if spec.needs_data] == ["chart", "table"]
    assert get_layout("chart").required == ("chart",) and get_layout("table").required == ("table",)


# ---------------------------------------------------------------- every layout is wired everywhere


def test_every_layout_has_a_renderer_and_the_renderer_knows_no_other_layout():
    renderers = set(registry._RENDERERS)
    assert {spec.name for spec in LAYOUTS} <= renderers
    assert renderers - {spec.name for spec in LAYOUTS} == {"sources"}  # the Sources slide is not a layout


def test_every_selectable_layout_has_a_prompt_rule_and_every_rule_belongs_to_a_layout():
    assert set(LAYOUT_RULES) == set(SLIDE_LAYOUTS)


# ---------------------------------------------------------------- the copies can no longer disagree


@pytest.mark.parametrize("raw", ["bullets", "bullet_point", "two_column", "two_cols", "Two Columns", "conclusion", "closing"])
def test_the_agent_and_the_renderer_resolve_every_alias_the_same_way(raw):
    in_agent, warnings = _normalise_layout(raw)
    slide = SlideContent(slide_number=2, title="T", layout_type=raw)
    in_renderer = planning._layout_of(slide)
    assert warnings == []
    assert in_agent == find_layout(raw).name
    # the renderer also needs the layout's data; with none it shows a bullet slide, like before
    assert in_renderer == in_agent


@pytest.mark.parametrize("raw, expected", [("comparison", "comparison"), ("stats", "stat_highlight")])
def test_a_layout_with_required_fields_is_resolved_by_the_agent_and_falls_back_in_the_renderer(raw, expected):
    assert _normalise_layout(raw) == (expected, [])
    # the slide has no side titles and no figures, so the renderer uses the layout's own fallback
    slide = SlideContent(slide_number=2, title="T", layout_type=raw)
    assert planning._layout_of(slide) == get_layout(expected).fallback


def test_a_conclusion_is_a_layout_of_its_own_and_is_no_longer_guessed_from_the_last_slide():
    assert _normalise_layout("conclusion") == ("conclusion", [])
    assert planning._layout_of(SlideContent(slide_number=9, title="Wrap up", layout_type="conclusion")) == "conclusion"


@pytest.mark.parametrize("name", ["chart", "table"])
def test_a_data_layout_without_its_data_is_drawn_as_a_bullet_slide(name):
    slide = SlideContent(slide_number=3, title="Data", layout_type=name)
    assert planning._layout_of(slide) == "bullet_points"


def test_an_unknown_layout_is_drawn_as_a_bullet_slide():
    assert planning._layout_of(SlideContent(slide_number=3, title="X", layout_type="timeline")) == "bullet_points"


# ---------------------------------------------------------------- limits: prompt and code use one number


def make_prompt(layout):
    return build_slide_prompt(
        presentation_title="Deck",
        audience="Team",
        style=None,
        slide_number=2,
        title="T",
        purpose="P",
        layout=layout,
        sources={},
    )


@pytest.mark.parametrize("name", SLIDE_LAYOUTS)
def test_the_prompt_asks_for_the_numbers_the_registry_holds(name):
    spec = get_layout(name)
    prompt = make_prompt(name)
    assert f"within {spec.max_slide_chars} characters combined" in prompt
    if spec.max_bullets:
        assert f"at most {spec.max_words_per_bullet} words and {spec.max_bullet_chars} characters" in prompt
        assert f"{spec.min_bullets} to {spec.max_bullets} " in prompt
        assert "Use as many distinct, supported points as the content needs" in prompt
        if spec.columns == 2:
            assert "per side" in prompt and "Keep the sides balanced" in prompt
    elif spec.max_stats:
        assert f"{spec.min_stats} to {spec.max_stats} big figures" in prompt
        assert f"value within {spec.max_stat_value_chars} characters" in prompt
        assert f"label within {spec.max_stat_label_chars}" in prompt
    else:
        assert f"at most {spec.max_subtitle_chars} characters in the subtitle" in prompt
    if spec.max_side_title_chars:
        assert f"side title within {spec.max_side_title_chars} characters" in prompt
    if spec.max_next_steps:
        assert f"up to {spec.max_next_steps} concrete next steps" in prompt
    for placeholder in ("{min}", "{max}", "{min_stats}", "{max_stats}", "{max_next_steps}", "{data_route}"):
        assert placeholder not in prompt  # every placeholder was filled


@pytest.mark.parametrize(
    "name, budget",
    [
        ("title", (0, 0, 0, 0, 180, 80, 100)),
        ("bullet_points", (3, 5, 16, 72, 415, 68, 0)),
        ("two_columns", (2, 4, 14, 75, 600, 68, 0)),
        ("comparison", (2, 5, 14, 75, 700, 68, 0)),
        ("chart", (1, 3, 14, 85, 320, 68, 0)),
        ("table", (1, 2, 14, 80, 230, 68, 0)),
        ("stat_highlight", (0, 0, 0, 0, 450, 68, 0)),
        ("conclusion", (2, 4, 16, 85, 480, 68, 0)),
    ],
)
def test_readability_budget_by_layout(name, budget):
    spec = get_layout(name)
    assert (
        spec.min_bullets, spec.max_bullets, spec.max_words_per_bullet,
        spec.max_bullet_chars, spec.max_slide_chars, spec.max_title_chars, spec.max_subtitle_chars,
    ) == budget


def test_chart_layout_reads_the_data_limits(monkeypatch):
    from app.presentations.data import limits

    monkeypatch.setattr(limits, "MAX_BAR_CATEGORIES", 9)
    assert get_layout("chart").chart_limits["max_bar_categories"] == 9
    assert "9 bar categories" in make_prompt("chart")


def test_changing_one_registry_entry_changes_both_the_prompt_and_the_trimming(monkeypatch):
    spec = get_layout("bullet_points")
    monkeypatch.setitem(
        layouts._LOOKUP,
        "bullet_points",
        dataclasses.replace(spec, min_bullets=2, max_bullets=4, max_words_per_bullet=9),
    )
    assert "Write 2 to 4 bullets" in make_prompt("bullet_points") and "at most 9 words" in make_prompt("bullet_points")

    many = SlideContentDraft(bullets=[Bullet(text=f"point {i}", source_ids=["S1"]) for i in range(8)])
    slide = generate_slide_content(
        SlideOutlineItem(slide_number=2, title="T", purpose="P", layout_type="bullet_points"),
        presentation_title="Deck",
        audience="Team",
        chunks=mock_chunks(2),
        client=FakeClient.sequence(many, many),
    )
    assert len(slide.bullets) == 4


def test_the_prompt_module_keeps_no_layout_table_of_its_own_numbers():
    # The generic bullet rule takes its numbers from the registry at prompt-build time.
    assert "3 to 5" not in " ".join(LAYOUT_RULES.values())
    assert hasattr(prompt_module, "get_layout")
