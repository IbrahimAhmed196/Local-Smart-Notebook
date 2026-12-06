"""Week 6 presentation edits (ARC-06): the ONE place that knows every slide layout.

Before this file the layouts were described four times (presentations/schemas/slide_content.py, the slide agent,
the slide prompt and the renderer) and the copies disagreed: the prompt asked for 3-5 bullets while
the code allowed 6, and the renderer accepted 'closing' / 'comparison' that the agent did not.

Now the schema, the outline, the prompt, the agent and the renderer all read LAYOUTS below.
To add a layout: add one LayoutSpec here, one prompt rule in presentations/prompts/slide_content.py and one
render function in presentations/pptx/layouts/ (tests/presentations/test_layouts.py fails if the renderer or the rule is missing;
the step-by-step guide is docs/presentation-architecture.md).

Week 6 presentation edits (OUT-02 / OUT-03 / OUT-04): `comparison`, `conclusion` (it replaces the renderer-only `closing`) and
`stat_highlight` are layouts of their own. `closing` stays as an alias of `conclusion`.

Data limits are read lazily from the spreadsheet validators' settings.
"""

from dataclasses import dataclass
from typing import Dict, Optional, Tuple

from app.presentations.schemas.images import IMAGE_PLACEMENTS

DEFAULT_LAYOUT = "bullet_points"  # the contract: an unknown layout is a bullet slide


@dataclass(frozen=True)
class LayoutSpec:
    name: str
    aliases: Tuple[str, ...] = ()  # other spellings the model or the renderer accepts
    min_bullets: int = 0  # per column (0 = the layout has no minimum)
    max_bullets: int = 0  # per column (0 = the layout has no bullets)
    max_words_per_bullet: int = 0
    max_bullet_chars: int = 0
    max_slide_chars: int = 0  # title, subtitle, bullets and next steps together; excludes notes, footers and chart/table data
    max_title_chars: int = 68
    max_subtitle_chars: int = 0
    columns: int = 1  # 2 = right_bullets is used as well
    required: Tuple[str, ...] = ()  # SlideContent fields that must be filled, else the `fallback` layout is used
    selectable: bool = True  # False = only the renderer chooses it; the outline and the model never do
    # --- OUT-02 / OUT-03 / OUT-04 ---
    fallback: str = DEFAULT_LAYOUT  # the layout drawn when a field in `required` is empty (comparison -> two_columns)
    max_side_title_chars: int = 0  # comparison: the title above each side (0 = the layout has no side titles)
    max_next_steps: int = 0  # conclusion: optional "next steps" after the takeaways (0 = the layout has none)
    min_stats: int = 0  # stat_highlight: how many big figures the prompt asks for ...
    max_stats: int = 0  # ... and how many the agent keeps (0 = the layout has no figures)
    max_stat_value_chars: int = 0  # the big number itself, with its unit: "632,000", "12.5%", "EGP 4.2M"
    max_stat_label_chars: int = 0  # what the number measures
    max_stat_note_chars: int = 0  # optional one-line context under the label
    optional_data: bool = False  # may take its numbers from a spreadsheet (the slide writer then shows DATA FILES)
    # --- IMG-01 / IMG-02: which picture placements the layout can draw (names from schemas/images.py) ---
    image_placements: Tuple[str, ...] = ()  # () = the layout never shows a picture
    default_image_placement: str = ""  # used when a slide's image has no placement of its own

    @property
    def supports_image(self) -> bool:
        return bool(self.image_placements)

    @property
    def needs_data(self) -> bool:
        """True for layouts built from a spreadsheet (they need a chart or a table)."""
        return bool({"chart", "table"} & set(self.required))

    @property
    def chart_limits(self) -> dict[str, int]:
        if "chart" not in self.required:
            return {}
        from app.presentations.data import limits

        return {
            "max_series": limits.MAX_CHART_SERIES,
            "max_bar_categories": limits.MAX_BAR_CATEGORIES,
            "max_line_points": limits.MAX_LINE_POINTS,
            "max_pie_slices": limits.MAX_PIE_SLICES,
        }


_TEXT_BUDGET = dict(min_bullets=3, max_bullets=5, max_words_per_bullet=16, max_bullet_chars=72, max_slide_chars=415)

LAYOUTS: Tuple[LayoutSpec, ...] = (
    LayoutSpec(
        "title",
        max_slide_chars=180,
        max_title_chars=80,
        max_subtitle_chars=100,
        image_placements=("right", "left", "background"),
        default_image_placement="right",
    ),
    LayoutSpec(
        "bullet_points",
        aliases=("bullets", "bullet_point", "bullet"),
        image_placements=("right", "left", "top", "full", "background"),
        default_image_placement="right",
        **_TEXT_BUDGET,
    ),
    LayoutSpec(
        "two_columns",
        aliases=("two_column", "two_cols"),
        min_bullets=2,
        max_bullets=4,
        max_words_per_bullet=14,
        max_bullet_chars=75,
        max_slide_chars=600,
        columns=2,
    ),
    # OUT-02: two labelled sides with aligned points. Without both side titles it is a plain two_columns slide, so no
    # right column is ever lost.
    LayoutSpec(
        "comparison",
        aliases=("compare", "versus"),
        min_bullets=2,
        max_bullets=5,
        max_words_per_bullet=14,
        max_bullet_chars=75,
        max_slide_chars=700,
        columns=2,
        max_side_title_chars=32,
        required=("left_title", "right_title"),
        fallback="two_columns",
    ),
    LayoutSpec(
        "chart", min_bullets=1, max_bullets=3, max_words_per_bullet=14,
        max_bullet_chars=85, max_slide_chars=320, required=("chart",),
    ),
    # The table renderer leaves only a short strip below the grid for supporting text.
    LayoutSpec(
        "table", min_bullets=1, max_bullets=2, max_words_per_bullet=14,
        max_bullet_chars=80, max_slide_chars=230, required=("table",),
    ),
    # OUT-04: 1 to 4 big figures. Every figure must come from a cited source or from a data fact computed by code.
    LayoutSpec(
        "stat_highlight",
        aliases=("stat", "stats", "stat_highlights", "key_figures"),
        max_slide_chars=450,
        min_stats=1,
        max_stats=4,
        max_stat_value_chars=20,
        max_stat_label_chars=48,
        max_stat_note_chars=90,
        required=("stats",),
        optional_data=True,
    ),
    # OUT-03: the explicit last slide (it replaces the renderer's old guess that the last bullet slide is the conclusion).
    # `bullets` are the takeaways; `next_steps` is the optional call to action. Each next step may use the same word
    # and character limits as a takeaway.
    LayoutSpec(
        "conclusion",
        aliases=("closing", "conclusions"),
        min_bullets=2,
        max_bullets=4,
        max_words_per_bullet=16,
        max_bullet_chars=85,
        max_slide_chars=480,
        max_next_steps=3,
        image_placements=("background",),
        default_image_placement="background",
    ),
)

# The layouts the outline and the slide writer may choose (a layout with selectable=False is left to the renderer).
SLIDE_LAYOUTS: Tuple[str, ...] = tuple(spec.name for spec in LAYOUTS if spec.selectable)
DATA_LAYOUTS: Tuple[str, ...] = tuple(spec.name for spec in LAYOUTS if spec.needs_data)


def _build_lookup() -> Dict[str, LayoutSpec]:
    lookup: Dict[str, LayoutSpec] = {}
    for spec in LAYOUTS:
        for key in (spec.name, *spec.aliases):
            if key in lookup:
                raise ValueError(f"layout name or alias '{key}' is used twice")
            lookup[key] = spec
    return lookup


_LOOKUP = _build_lookup()

for _spec in LAYOUTS:
    if _spec.fallback not in _LOOKUP:
        raise ValueError(f"layout '{_spec.name}' has the unknown fallback '{_spec.fallback}'")
    if _spec.image_placements and _spec.default_image_placement not in _spec.image_placements:
        raise ValueError(f"layout '{_spec.name}' has a default image placement it does not support")
    if not set(_spec.image_placements) <= set(IMAGE_PLACEMENTS):
        raise ValueError(f"layout '{_spec.name}' lists an unknown image placement")


def normalise_name(raw: Optional[str]) -> str:
    """'Two Column' / 'TWO-COLUMNS' -> 'two_column' / 'two_columns'."""
    return (raw or "").strip().lower().replace(" ", "_").replace("-", "_")


def find_layout(raw: Optional[str], selectable_only: bool = False) -> Optional[LayoutSpec]:
    """The layout a name or alias stands for, or None when it is unknown.

    selectable_only=True is for the outline and the slide writer: renderer-only layouts count as unknown.
    """
    spec = _LOOKUP.get(normalise_name(raw))
    if spec is not None and selectable_only and not spec.selectable:
        return None
    return spec


def get_layout(name: str) -> LayoutSpec:
    """The layout with this exact (already normalised) name; raises KeyError when there is none."""
    spec = _LOOKUP.get(name)
    if spec is None or spec.name != name:
        raise KeyError(name)
    return spec
