# Visual storytelling themes

The renderer now uses a distinct visual composition for each infographic type. The default templates include local CSS/HTML visuals and topic-aware symbols, so the output is not text-only when the optional image model is disabled.

- `process`: connected numbered step cards with arrows and per-step visual markers.
- `timeline`: alternating milestone cards, chronology rail, date pills, milestone labels, and visual markers.
- `comparison`: illustrated option headers, full metric matrix, and mini horizontal bar charts for numeric metrics shared by at least two options.
- `statistics`: KPI cards, numeric bar charts, and explanatory insight cards.

## AI-generated image assets

The `with_illustration` and `with_step_icons` query parameters on `/api/infographic/generate-image` still enable SD-Turbo artwork locally. AI-generated images are embedded as data URLs in the returned HTML/PNG. If the model is not enabled or an item has no generated image, the theme-specific visual marker remains visible as a graceful fallback.

## Verify

Render the sample JSON files with `python -m app.infographic.render_samples output_dir` and inspect `timeline.png`, `comparison.png`, `statistics.png`, and `process.png`.
