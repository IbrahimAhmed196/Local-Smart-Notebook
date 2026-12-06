# Slide content: what it takes, what it returns

`presentations/slide_content_agent.py` turns the **outline** (from `presentations/outline.py`) into the **deck JSON** that the renderer (`presentations/pptx/`) draws.
It writes one slide at a time with the local model (Qwen2.5-7B-Instruct through `llm/ollama_client.py`, temperature 0.1).

```python
from app.presentations.slide_content_agent import generate_presentation_content

deck = generate_presentation_content(
    outline,                       # PresentationOutlineResponse from the outline step
    chunks_for_slide=my_adapter,   # callable(SlideOutlineItem) -> list[SourceChunk]   (RAG, or plain text for now)
    data_files=sources_from_documents(spreadsheet_documents),   # CSV/XLSX of the notebook (presentations/data/)
    style="professional",          # optional
    on_progress=lambda done, total: ...,   # optional: lets a background job report "slide 3 of 8"
)                                  # -> PresentationContent
```

## Who does what
| The LLM | The code |
|---|---|
| writes subtitle, bullets, speaker notes | checks slide text against the layout registry and validates cited ids against the sources shown. The correction prompt names the violations so the model can revise its draft |
| cites sources with short ids (`S1`, `S2` ...) | maps them back to the real `chunk_id`s and builds the slide's `citations` list |
| **names** the file, sheet and columns of a chart or table | reads the real file with pandas and computes every number (`presentations/data/`); the model sees a short description of each column (below) and, after the chart or table is built, the data facts (below), but never a number it could use without a citation |

A chart or table with an invalid data specification gets one correction with the validator's error and the spreadsheet catalog.
If the revised specification still fails, the writer requests a `bullet_points` slide from the supplied evidence. The slide warning names
the failed data choice. When the fallback produces no usable content, the slide keeps its title, sets `is_placeholder: true`, and reports
that it needs attention.

## Chart and table checks (`check_chart` in `presentations/data/chart_builder.py`, `check_table` in `presentations/data/table_builder.py`)
*Week 6 presentation edits (DAT-02).* The checks return a `CheckResult`: the chart (or table) plus a list of `Issue(code, severity, message, hint)`
instead of stopping at the first problem. An **error** means nothing can be drawn (`result.ok` is false, `result.data` is `None`; this is what
GEN-06 can feed back to the model). A **warning** means it is drawn, but the reader should know; the slide writer adds the message and the hint to
the slide's `warnings`. `build_chart_data` / `build_table_data` still exist and raise `SlideDataError` (with `.code` and `.hint`; it was called `ChartToolError` before ARC-09) on an error.

| code | severity | rule |
|---|---|---|
| `unknown_document`, `unknown_sheet`, `unknown_column`, `unreadable_file` | error | the spec does not match the file |
| `no_value_column`, `no_numbers`, `empty_result` | error | nothing numeric to draw (after cleaning, and after removing empty cells) |
| `pie_negative`, `pie_total_zero` | error | a pie needs values that are not negative and a total above 0 |
| `too_few_points` | error | a line needs at least 2 points, a pie at least 2 slices |
| `invalid_chart_data`, `invalid_table_data` | error | the built data fails the schema checks (for example two series with the same name) |
| `categories_truncated` | warning | bar charts keep the highest categories by the first series and show `Top N of M` in the chart title |
| `pie_slices_grouped` | warning | smaller pie slices are combined into `Other` to preserve the total |
| `points_truncated` | warning | a long line chart keeps the latest ordered points, or the first points in source order when x is text |
| `line_invalid_x` | warning | some values in an otherwise ordered line axis could not be parsed and were dropped |
| `invalid_filter_value`, `no_filter_matches` | error | a source filter has an incompatible value or matches no rows |
| `too_many_series`, `pie_extra_series` | warning | more value columns than `presentation_chart_max_series` (4), or more than one on a pie: the first are kept |
| `scale_mismatch` | warning | one series is `presentation_chart_scale_ratio_warning` (100) times bigger than another: the small one looks flat |
| `x_looks_like_id` | warning | a bar / pie x column with almost as many different values as rows (and over the limit) |
| `duplicate_x` | warning | aggregation `none` but an x value repeats |
| `column_mostly_empty` | warning | a value column has numbers in fewer than half of its rows (the other rows are left out) |
| `line_x_not_ordered` | warning | a line whose x column is text; a date or number x column is sorted instead |
| `columns_truncated`, `rows_truncated` | warning | a table over `presentation_table_max_columns` (6) / `presentation_table_max_rows` (15) |
| `empty_column`, `long_cells` | warning | a table column empty in the rows shown; cells over `presentation_table_max_cell_chars` (60) characters |
| `formulas_not_calculated` | error | an Excel column of formulas that were never calculated (open the file in Excel, save it, upload it again) |

Table and chart specs accept `filters` of the form `{"column": "Year", "operator": "eq", "value": 2024}`. All filters must match, and dates can use ISO strings with operators such as `gte` and `lt`. Filtering happens before chart aggregation. Tables then apply `sort_by` and `sort_order` (`asc` or `desc`) before `max_rows`. Sort and filter columns can be omitted from the displayed columns.

Generated tables carry one `column_formats` entry per column. Years, IDs, codes and phone numbers display without digit grouping. Currency columns retain their unit in the header, numeric percentage cells use fractions such as `0.125` for `12.5%`, and text cells retain their source spelling.

## The data catalog the model reads (`describe_sources`)
*Week 6 presentation edits (DAT-05).* The slide writer **and the outline step** get the same `DATA FILES` text. Each sheet shows its row count,
and each column its kind plus, in square brackets, the number of distinct values and example labels (text) or the smallest and biggest value
(number, date). Whatever a limit left out is counted ("2 more columns of this sheet are not listed"). Example:

```
DATA FILES (spreadsheets you may use; column kinds are in parentheses, details about the values are in square brackets and are not part of the column name):
- document_id=1, file "sample_sales.csv"
    (single table), 8 rows: Region (text) [4 distinct, e.g. North, South, East, West], Revenue (number) [8 distinct, 45000 to 120000], ...
```

The kind of a column is still detected from the first `presentation_catalog_sample_rows` (50) rows; the row count, distinct counts and ranges look at the whole
sheet. The catalog describes the data; it never holds a **computed** value (a sum, an average): those reach the model only as data facts.
Note that a range shows the smallest and biggest real cell value, and example labels are real labels from the file.

## Data facts for chart and table slides
*Week 6 presentation edits (DAT-06).* The model chooses a chart without seeing it, so its bullets used to be vague or invented. Now, once the chart
or table is built, Python computes simple facts from its numbers: the count, the total, the average, the highest (with its share of the total) and
the lowest category, and, for a line, the change from the first to the last point. For a table, the total and the highest / lowest row of its number
columns. They describe the categories or rows **shown**, and each says so. A total or an average is skipped for aggregation `mean`.

```
[D2] Total Revenue across the 4 categories shown: 632,000.
[D4] Highest Revenue: North with 200,000 (31.6% of the total).
```

The slide is then written a second time (a short extra model call; `PRESENTATION_SLIDE_DATA_FACTS=false` skips it) with the facts as citable sources
`D1`, `D2` ...; only the bullets and speaker notes of the second answer are used, the chart or table stays the first answer's choice. A bullet
that cites a fact but quotes a number found in none of its cited sources gets a warning. In the finished slide:

- the bullet's `source_ids` hold real ids such as `s4-D4` (the slide number keeps them unique);
- `citations` has one entry per cited fact: `source_id` `s4-D4`, `filename` the chart's source label, and **`text`** the fact itself (a new optional
  field of `Citation`; it is `null` for a document citation);
- if the second call fails, the first bullets are kept and a warning says so. The facts are plain `DataFact(fact_id, text)` objects; a
  `stat_highlight` slide reuses them for its figures (OUT-04).

## Layouts (the registry in `presentations/schemas/layouts.py`)
*Week 6 presentation edits (ARC-06).* One registry (`LAYOUTS`) holds every layout's name, aliases, bullet limits, word limit and required
fields. The schema, the outline, the prompt, the slide agent and the renderer all read it, so they cannot disagree any more
(`SLIDE_LAYOUTS` in `presentations/schemas/slide_content.py` is just the registry's list of layouts the model may choose).

| layout | fields used | bullet range | aliases |
|---|---|---|---|
| `title` | `subtitle` | none | |
| `bullet_points` | `bullets` | 3 to 5 | `bullets`, `bullet_point`, `bullet` |
| `two_columns` | `bullets` = left column, `right_bullets` = right column | 2 to 4 per column | `two_column`, `two_cols` |
| `comparison` | `left_title` + `bullets`, `right_title` + `right_bullets` | 2 to 5 per side | `compare`, `versus` |
| `chart` | `chart` (categories + series, already computed) and `bullets` | 1 to 3 | |
| `table` | `table` (columns + rows, already read) and `bullets` | 1 to 2 | |
| `stat_highlight` | `stats` (1 to 4 figures) | none | `stat`, `stats`, `stat_highlights`, `key_figures` |
| `conclusion` | `bullets` = takeaways, `next_steps` (optional) | 2 to 4 takeaways, 0 to 3 next steps | `closing`, `conclusions` |

The prompt lets the model choose a count within the layout's range and asks for balanced columns. Each layout sets its own word, bullet character
and combined character limits. The combined limit counts the title, subtitle, both columns and next steps. A correction can cover both text and
citation issues in one call. Each slide gets at most one text correction, shared with the data-facts pass. If problems remain, the writer keeps the
first distinct points that fit, shortening only at sentence or word boundaries. The writer records the issues in `warnings` and keeps fewer
points when there is too little usable text. Every slide also has `speaker_notes` and `citations`.
The renderer treats an unknown layout as `bullet_points`. A layout whose `required` fields are empty is drawn as the layout's `fallback`:
a `chart` / `table` slide without its data is a `bullet_points` slide, a `comparison` without both side titles is a `two_columns` slide (so
no right column is ever lost), and a `stat_highlight` without figures is a `bullet_points` slide.

### Comparison, conclusion and stat highlight
*Week 6 presentation edits (OUT-02, OUT-03, OUT-04 and REN-02, REN-03, REN-04).* New optional fields of `SlideContentDraft` and `SlideContent`
(a deck stored before them still loads): `left_title`, `right_title`, `next_steps` (a list of bullets) and `stats` (a list of `StatItem`).
The outline item (`SlideOutlineItem`) also has optional `left_title` and `right_title`, which the slide writer uses when the model leaves
its own out.

- **`comparison`**: the model writes both side titles (at most 32 characters; a longer one is cut between words and a warning says so) and
  the bullets of each side, which should be aligned and equal in number (different numbers give a warning). Without both titles the slide
  becomes `two_columns` (warning). The renderer draws two cards, each with its title, and a "VS" badge ("مقابل" in Arabic) between them.
- **`conclusion`**: `bullets` are 2 to 4 takeaways and `next_steps` are up to 3 optional next steps / a call to action. It replaces the
  renderer-only `closing`, which stays as an alias. The renderer no longer guesses that the last bullet slide is a conclusion: only a slide
  whose layout is `conclusion` gets the takeaway cards and the "Next steps" panel. A conclusion restates the deck, so a takeaway without a
  citation is not warned about (an invalid source id still is).
- **`stat_highlight`**: `stats` holds 1 to 4 `StatItem(value, label, note, source_ids)`. The model never calculates a number. The value
  (at most 20 characters, for example `632,000` or `12.5%`) is copied from a source, and the agent **drops any figure** that has no number,
  cites no shown source, or whose number is not in a source it cites (the check is on the numbers, so `12%` matches "12 percent" and
  Arabic digits and separators are read as numbers). When no figure survives, the slide becomes `bullet_points` with a warning.
  The sources can be document chunks (`S1`) or **data facts** (`D1`): a stat slide may fill `chart` or `table` to name a spreadsheet (that
  data is used only to compute the facts and is not drawn), and the slide is then written a second time from the DATA FACTS exactly as
  for a chart slide (DAT-06). The finished slide has `chart` and `table` empty, and its `citations` hold the facts with their `text`.
  The renderer draws one card per figure with the number as large as fits its card (a number is never wrapped), its label and its note.

### Text fit (REN-05)
python-pptx never shrinks text, so every layout measures its text and chooses the font size itself (`presentations/pptx/textfit.py`):
each character has an advance width from `pptx/font_metrics.json` (made by `scripts/build_font_metrics.py` from Carlito, which has Calibri's
metrics, and DejaVu fonts, which are wider than Georgia / Arial; nothing has to be installed). A paragraph is wrapped at spaces, the box is
the shape minus the text-frame insets (0.1 in sides, 0.05 in top and bottom) and the bullet indent, and the size is the largest from the
layout's base size down to its minimum at which every paragraph fits. The estimate is a little pessimistic on purpose (widths x 1.04; Arabic
letters use a weighted average of their initial / medial / final forms). When even the minimum does not fit, the deck is still built and the
renderer reports it: `build_pptx(..., warnings=[...])` receives `"Slide 4: The bullets does not fit its box even at 14 pt - shorten the text"`
and the builder logs the same line. Minimum sizes: title 20 pt (title slide 24), bullets 14, comparison bullets 12, stat number 14, table
10 (a table's rows are measured too, because a wrapping cell makes its row taller). The footer is one line: it shrinks to 9 pt, then is cut
with an ellipsis.

### Images (IMG-01, IMG-02)
One schema, `ImageSpec` in `presentations/schemas/images.py`, is used by the outline (`SlideOutlineItem.image_intent`) and by a finished slide
(`SlideContent.image`). Both default to none, so a deck or outline stored before images existed still loads; the old outline placeholder
`{"wanted": true, "description": "..."}` is read as `mode: "generate"` with that description as the prompt.

| field | meaning |
|---|---|
| `mode` | `none` (default), `generate`, `library` (an image already stored for the notebook), `upload` |
| `prompt`, `negative_prompt` | for the image generator; in an outline, `prompt` is a short description of the picture that is wanted |
| `asset_id` | the stored file (empty until it exists) |
| `origin` | `generated`, `document_figure` or `user_upload`. `generate` implies `generated` and `upload` implies `user_upload`; a clash is a validation error |
| `attribution`, `caption`, `alt_text` | credit line (a model, a photographer, `report.pdf, p.4`), the caption shown under the picture, and the text for screen readers |
| `placement` | `right`, `left`, `top`, `full`, `background`; empty = the layout's default |

The registry gives `title` three placements (`right`, `left`, and `background`), with `right` as the default.
`bullet_points` supports all five placements and also defaults to `right`. `conclusion` uses `background` behind its cards and next-steps panel.
Other layouts ignore images and emit a warning.

The renderer (`pptx/images.py`) is given an `image_resolver(asset_id) -> Path | bytes | None` (`build_pptx(..., image_resolver=...)`;
`FolderResolver(folder)` is a safe one that never leaves its folder). It does not generate, search or store images. It decodes the file
completely (PNG, JPEG, GIF, BMP, TIFF and WebP are accepted; others are refused), straightens EXIF rotation, and embeds PNG or JPEG.
A picture fills its box and is cropped to the box's shape, except a `document_figure`, which is shown whole. Right-to-left decks are
mirrored like every other layout. Under the picture: the caption (at most two lines) and a provenance line chosen from `origin`:
*AI-generated illustration* (always shown for a generated image, whatever its caption says, so it is never presented as evidence),
*Figure from report.pdf, p.4*, *User image*, each with an Arabic version in `pptx/constants.py`. The alt text is `alt_text`, else the
caption, else "Illustration for the slide '<title>'".

If the picture cannot be used (no resolver, no `asset_id`, file missing, empty, too large, not an image, a path outside the folder) the
slide is drawn without it, at full width, and the warning `"Slide 3: image 'x.png' was not found - the slide was drawn without its
picture"` is reported like a text-fit warning. A placement the layout cannot draw falls back to its default (warning); `full` on a slide that
has bullets becomes `right` (warning), so text is never hidden. Not done yet: nothing creates or stores images (IMG-03 to IMG-08), and
`render_deck` passes no resolver until the asset store (IMG-06) exists, so a stored deck with an image is drawn without it and warns.

**To add a layout:** add one `LayoutSpec` in `presentations/schemas/layouts.py`, one rule in `LAYOUT_RULES` (`presentations/prompts/slide_content.py`) and one
render function in `presentations/pptx/layouts/`. `tests/presentations/test_layouts.py` fails if the rule or the renderer is missing. The tests and sample files that change with a new public layout are listed in the step-by-step guide, `docs/presentation-architecture.md`.

## Sample files (the renderer tests start from these)
`docs/samples/sample_outline.json`, `sample_deck.json` (one slide of every layout) and `sample_sales.csv` (the file behind the chart and table).
They are produced by `tests/presentations/slide_samples.py`; a test fails if the schema or the agent changes without rewriting them
(`python tests/presentations/slide_samples.py`, with `PYTHONPATH=.:backend` from the repository root).

## Running with the real model
```bash
ollama pull qwen2.5:7b-instruct      # about 4.7 GB, once
ollama serve                         # if it is not already running
```
The tests do not need Ollama: they use a fake client.

## Settings (`core/config.py`, set them in `.env`)
*Week 6 presentation edits (ARC-07).* Nothing a deployer may want to tune is hard-coded any more. Every value below has a default
equal to the old hard-coded one, so nothing changes until you set it; the full list with comments is in `.env.example`.

| What | Setting (env var, upper case) | Default |
|---|---|---|
| Model for the outline and the slides | `presentation_model` (`PRESENTATION_MODEL`) | `qwen2.5:3b` (the docs above recommend `qwen2.5:7b-instruct`) |
| Ollama URL | `ollama_base_url` (`OLLAMA_BASE_URL`, shared with chat) | `http://localhost:11434` |
| Temperatures | `outline_temperature`, `slide_temperature` | 0.3, 0.1 |
| Context window | `presentation_num_ctx` | 8192 |
| Attempts | `ollama_json_max_attempts` (bad JSON), `slide_max_attempts` (draft correction budget for citations and text) | 2, 2 |
| Chart limits | `presentation_chart_max_bar_categories`, `presentation_chart_max_pie_slices`, `presentation_chart_max_line_points` | 12, 8, 24 |
| Table limits | `presentation_table_max_rows`, `presentation_table_max_columns` | 15, 6 |
| Chart / table checks (DAT-02) | `presentation_chart_max_series`, `presentation_chart_scale_ratio_warning`, `presentation_table_max_cell_chars` | 4, 100, 60 |
| Example labels per text column (DAT-05) | `presentation_catalog_example_labels` (0 = none) | 5 |
| The facts pass (DAT-06) | `presentation_slide_data_facts` (`false` = no second call per chart / table slide) | true |
| What the model is told about spreadsheets | `presentation_catalog_max_files`, `presentation_catalog_max_sheets`, `presentation_catalog_max_columns`, `presentation_catalog_sample_rows` | 5, 5, 15, 50 |

A nonsense value (for example `SLIDE_TEMPERATURE=9` or zero attempts) stops the app at start with a clear message. The limits are read
when the app starts, so restart it after changing `.env`. Not moved yet: `infographic/analysis.py` has its own Ollama call and model
constant (align it later), and the source-text limits in the slide agent (`MAX_SOURCES_PER_SLIDE`, `MAX_SOURCE_CHARS`).

## Structured output (JSON schema in Ollama's `format`)
*Week 6 presentation edits (LLM-02).* `llm/ollama_client.py` now sends the response schema itself in Ollama's `format` field instead of
the word `"json"`. Ollama then cannot produce text that is not valid JSON for that schema, and enums are respected: the outline's
`layout_type` is one of the registry layouts, and a chart's `chart_type` / `aggregation` are real values. The schema is still written in
the system prompt too.

- **Old Ollama:** a server that answers HTTP 400 to a schema is detected once, logged, and the same request is repeated with
  `format="json"` (the old mode). That repeat does not use up one of the retry attempts.
- **Switch it off:** `OLLAMA_STRUCTURED_OUTPUT=false` forces the old mode.
- **The pydantic models are unchanged**, so their tolerant validators (a string for a list, `"average"` for `"mean"`) still work in the old mode.
  The schema itself is stricter than those validators, on purpose.
- `tests/test_ollama_structured_output.py` checks that our two response schemas stay valid constraints (every `$ref` resolves, `Optional`
  fields stay nullable, fields with defaults stay optional, valid sample answers pass `jsonschema`).

### Retry rate before / after
The number of invalid-JSON retries has to be measured with the real model; the tests cannot do that. Run, with Ollama running:

```bash
python scripts/measure_json_retries.py                  # 10 outline requests per mode
python scripts/measure_json_retries.py --target slide   # 10 chart-slide requests per mode
```

and paste the tables it prints here (not measured yet):

| Target | Mode | Requests | Bad answers (retries) | Retry rate | Failed runs |
|---|---|---|---|---|---|
| outline | `format="json"` (before) | | | | |
| outline | JSON schema (after) | | | | |
| slide | `format="json"` (before) | | | | |
| slide | JSON schema (after) | | | | |

