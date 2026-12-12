import json
from pathlib import Path

from app.infographic.image_generation import _style_lock
from app.infographic.rendering import render_html
from app.infographic.schema import InfographicPlan
from app.infographic.themes import (
    THEME_NAMES,
    THEMES,
    choose_theme_name,
    resolve_theme,
)

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


def _sample_plan(name: str = "statistics") -> InfographicPlan:
    return InfographicPlan.model_validate(
        json.loads((SAMPLES / f"{name}.json").read_text(encoding="utf-8"))
    )


def test_all_ten_palettes_have_valid_css_vars():
    assert len(THEME_NAMES) == 10
    for name in THEME_NAMES:
        t = THEMES[name]
        assert f"--hero-bg:{t.hero_bg}" in t.css_vars
        assert f"--accent:{t.accent}" in t.css_vars
        assert len(t.tones) == 4
        assert len(t.bar_colors) >= 6


def test_topic_aware_theme_selection_english_and_arabic():
    solar = choose_theme_name(title="Solar Renewable Energy", summary="Clean climate sustainability")
    ai = choose_theme_name(title="Deep Learning & LLM", summary="Neural network algorithms")
    finance = choose_theme_name(title="Annual Banking Revenue", summary="Investment market profit")
    transport = choose_theme_name(title="Urban Metro & Bus Commute", summary="City traffic vehicles")
    ar_health = choose_theme_name(title="الرعاية الصحية في المستشفيات", summary="علاج المرضى والوقاية الطبية")
    ar_cyber = choose_theme_name(title="الأمن السيبراني وحماية الخوادم", summary="تشفير البيانات والبنية التحتية")

    assert solar in ("emerald", "teal")
    assert ai in ("violet", "ocean")
    assert finance in ("amber", "cobalt")
    assert transport in ("sunset", "amber")
    assert ar_health in ("crimson", "plum")
    assert ar_cyber in ("slate", "cobalt")
    assert len({solar, ai, finance, transport}) == 4


def test_color_depends_only_on_topic_not_user_color_words():
    # Mentioning "red" or "purple" in text does NOT override the solar/environment topic
    solar_with_color_words = choose_theme_name(
        title="Solar Renewable Energy",
        summary="Clean climate sustainability and forest conservation (make it red or purple)",
    )
    assert solar_with_color_words in ("emerald", "teal")


def test_rendered_html_and_ai_art_adopt_topic_theme():
    plan_transport = _sample_plan("statistics")  # Urban Transport Survey -> sunset/amber
    plan_arabic = _sample_plan("arabic_process")

    t_transport = resolve_theme(plan_transport)
    t_arabic = resolve_theme(plan_arabic)

    html_transport = render_html(plan_transport, interactive=False)
    html_arabic = render_html(plan_arabic, interactive=False)

    assert f'data-theme="{t_transport.name}"' in html_transport
    assert f"--hero-bg:{t_transport.hero_bg}" in html_transport
    assert f'data-theme="{t_arabic.name}"' in html_arabic
    assert f"--hero-bg:{t_arabic.hero_bg}" in html_arabic

    style_em, key_em = _style_lock("emerald")
    assert key_em == "emerald" and "forest green" in style_em
