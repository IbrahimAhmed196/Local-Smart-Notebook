# Interactive HTML + grounded storytelling

Two additions on top of the existing pipeline. Nothing upstream changed
(`analysis.py`, `schema.py`, `data_validation.py`, layout selection).

## 1. Storytelling (PNG **and** HTML)

`storytelling.py` turns the validated plan into a narrative. It never calls an LLM and never
invents a fact: every sentence is a template filled with values that already passed
validation (ranks, ratios, durations between validated dates). Wording is neutral
("highest", not "best") because higher is not always better (cost vs. speed).

| Layout | What the reader now gets |
|---|---|
| statistics | Chapters; bars **ranked** high→low with rank numbers; per-chart line "Highest X · Lowest Y" + spread pill (e.g. `5.3×`; skipped when the lowest is 0); duplicate highlight strip removed |
| comparison | ▲ highest / ▼ lowest marked per row (only for numeric values with the same unit); per-option "▲ 2 ▼ 1" badges; ranked charts + insights |
| process | Journey bar; "Start here / Step n of N / Final step" pills; end-result takeaway |
| timeline | Proportional **time ruler**; "6 years later" pills on the axis; longest-wait takeaway |
| all | Chapter headings and a closing **Key takeaways** block |

Fixed wording exists in English and Arabic (`STRINGS` in `storytelling.py`); it follows the
existing RTL detection. To add a language, add one more dict.

## 2. Interactivity (HTML only)

One dependency-free script (`templates/interactive.js`) is inlined, so the file stays
self-contained and offline. It enhances server-rendered markup; if it fails, the page is
still the complete static infographic.

- **Animated reveal**: bars grow, numbers count up, cards fade in on scroll; reading-progress bar.
- **Hover/focus tooltips** on bars: value, rank, share of the top value, source names.
- **Spotlight**: click a bar, KPI, matrix header/cell or a chip to dim everything but one option across *all* charts.
- **Sort toggle**: ranked ↔ original order (animated).
- **Source popovers**: click any `[1–3]` to read the cited excerpt; the matching footer entry lights up.
- **Evidence panels**: click a timeline card / insight tile to reveal the source excerpts behind it.
- **Process stepper**: ◀ ▶ / Play / arrow keys (reversed for RTL) walk the steps; journey bar follows.
- **Timeline**: milestones light up as you scroll; ruler progress fills; ruler dots jump to cards.
- **Comparison**: toggle highest/lowest highlighting; Replay and Reset buttons.
- Keyboard accessible (Tab/Enter/Space), `prefers-reduced-motion` respected, print shows everything.

## API

```
POST /api/infographic/render?format=html&interactive=true      (default)
POST /api/infographic/generate-image?format=html&interactive=false   # static HTML
```
`format=png` is always static: the screenshot is taken from the non-interactive render, so
animation start-states and controls can never leak into an image.
In code: `render_html(plan, interactive=True)`, `render_infographic(plan, "html", interactive=...)`.

## Files

New: `storytelling.py`, `templates/story.css`, `templates/interactive.js`,
`tests/test_interactive_storytelling.py`, `examples/interactive/*.html`.
Changed: `view_model.py` (ranking, flags, evidence, story hook), `rendering.py`, `router.py`,
`templates/*.html`.

## Security note

Source text reaches the page in two places. Template text is autoescaped; the client data is
embedded with Jinja's `tojson` (escapes `<`, `>`, `&`), and the script builds tooltips with an
`esc()` helper. A regression test injects `</script><img onerror=…>` into a source excerpt.

## Known gaps

- `tests/test_layout_selection.py::test_comparison_selects_comparison_without_ai` fails on the
  original code too (the heuristic returns `statistics`); not touched here.
- Chrome text in the older templates ("THE BIG PICTURE", "SOURCES", "MILESTONE 01") is still
  English in Arabic output, as before. New story text is localized.

## Why a page can come out as "cards only" (and what now prevents it)

Charts are drawn only for a measure that **at least two items share**. Local LLMs often broke that:

| LLM output | Before | Now |
|---|---|---|
| `"value": "22%"` (number as text) | plain chip, never charted | coerced to `22` + unit `%` (`metric_normalization.coerce_numeric`); years/ranges stay text |
| `"USD/MWh"` vs `"USD per MWh"` vs `"$"` | different measures | `unit_key` normalizes spelling/plurals/synonyms |
| `"Cost"` vs `"Average cost"` vs `"Cost per MWh"` | different measures | `cluster_metrics`: names overlap **and** units compatible (missing unit = unknown) |
| nothing shared, but several numbers share a unit | cards only | fallback chart "Values in GW" (bars labelled "Item · metric") |

Also: the system prompt now tells the model to reuse identical metric names/units and put bare
numbers in `value`; a warning is logged when a statistics plan has numbers but no chart.
True synonyms ("Jobs" vs "Employment") can't be merged without guessing: they stay as chips.
Samples: `samples/electricity_statistics.json` (clean) and `..._messy.json` (realistic LLM output;
0 charts on the previous code, 5 now).

## Compact mode (shorter + narrower)

```
POST /api/infographic/generate-image?format=png&compact=true            # ~900px wide, 40-60% less area
POST /api/infographic/generate-image?format=png&compact=true&width=700  # force any width, 480-2400
POST /api/infographic/render?format=html&width=1000                     # width alone also works
```
Code: `render_infographic(plan, "png", compact=True, width=None)`, `render_html(plan, compact=True)`,
`render_to_file(plan, "x.png", compact=True)`.

`compact` is a real layout, not a screenshot shrink: smaller hero without art, no KPI/highlight strips
(they repeat the charts), no chapter blurbs, at most 2 takeaways, 2-column tight charts without bar
icons, smaller cards (process capped at 3 columns). Default widths: statistics/process 900,
timeline 860, comparison 920+ (grows with the number of options). An explicit `width` always wins.
Measured on the samples: statistics -60%, process -54%, timeline -42%, comparison -60% area.
The timeline shrinks least because its zig-zag axis is inherently tall.

Compact timeline: one column (axis on the start edge, every card on the same side), label + date on
one line, 720px wide. Sample: 1100x2443 -> 720x1410 (-65% area).

## Summary page (illustrated poster, Gemini/NotebookLM style)

```
POST /api/infographic/generate-image?format=png&layout=summary
POST /api/infographic/generate-image?format=png&layout=summary&compact=true     # 760px wide
POST /api/infographic/render?format=html&layout=summary                         # interactive
```
`layout` = `auto` (default: the plan's own type) | `summary` | `statistics` | `comparison` | `process` | `timeline`.
`summary` works on ANY plan type; the LLM schema is unchanged. In code: `render_infographic(plan, "png", layout="summary")`.

Look: paper-dot background, thick ink outlines with hard offset shadows, flat colour, ribbon section titles,
a sticky-note "short version", sticker stat tiles (donut ring for percentages), numbered "station" cards on a
dashed path, chevron steps (process) or a milestone road (timeline), outlined bars, a dark bottom-line banner.

**Pictograms**: ~30 built-in flat SVG icons (`poster_icons.py`: sun, wind, drop, bolt, bus, car, rocket, lock,
database ...) picked deterministically from the item's own words (title first), e.g. "Solar" -> sun, "Deployment" ->
rocket. Unknown topics rotate through generic icons. No fonts, no network, no image model. If you generate
per-item illustrations (`with_step_icons=true`, SD-Turbo) those replace the pictograms automatically; the plan's
hero illustration (if any) replaces the hero icon.

Everything shown is computed from the validated plan (ranks, ratios, counts, durations); nothing is invented.
Interactive HTML keeps tooltips, source popovers, evidence on card click, expand-all and bar -> card spotlight.
Adding an icon: add an SVG body to `_ICONS` and a `(name, regex)` line to `_LEXICON`.

## Bug fixed in this round
`view_model.py` used `logging` without importing it; a statistics plan with numbers but no chartable measure
raised NameError instead of logging the warning. Fixed; covered by the new summary tests.
