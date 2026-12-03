"""Prompt used to generate presentation outlines."""

# Week 6 presentation edits (OUT-02 / OUT-03 / OUT-04): one line for each layout that needs more than its name.
# generate_outline() adds only the lines of the layouts it offers. OUT-05 rewrites the rest of this prompt.
LAYOUT_NOTES = {
    "comparison": (
        '- Use layout_type "comparison" when two things are set side by side (before and after, option A and option B). '
        "Fill left_title and right_title with the names of the two sides."
    ),
    "stat_highlight": (
        '- Use layout_type "stat_highlight" for 1 to 4 key figures. The purpose names the figures to show; '
        "they must come from the documents or the spreadsheets, never from your own estimate."
    ),
    "conclusion": '- The conclusion slide has layout_type "conclusion". Use it once, as the last slide.',
}

OUTLINE_PROMPT = """Create the outline of a presentation.
 
TOPIC: {topic}
NUMBER OF SLIDES: {count}
AUDIENCE: {audience}
STYLE: {style}
 
RULES:
- Number outline slides consecutively starting at 1. Slide 1 has layout_type "title".
- layout_type must be one of: {layouts}.
- Use at most {deck_title_chars} characters for the deck title and {slide_title_chars} for other slide titles.
- Give each slide a one-sentence purpose that says what the slide must show.
- Follow a logical order: introduction, the main points, then a conclusion slide.
- Write in the same language as the DOCUMENT EXCERPTS.
- Preserve explicit user requirements in each relevant slide's purpose.
- For a requested chart, the purpose must specify its chart type, categories, measure, and aggregation.
- For a requested table, the purpose must specify the requested columns and record count.
- Use layout_type "chart" for charts; record bar, line, or pie in the purpose.
- Give each slide a distinct purpose. Avoid repeating the same findings across slides.
- Do not add a Q&A slide unless the user requests one.
- The requested outline count already excludes the separately rendered Sources slide. Do not create a Sources slide.
- Include exactly one concluding slide, as the last outline slide, with layout_type "conclusion".
- Do not add separate Closing Remarks, Summary, Thank You, or Q&A slides that repeat the conclusion.
- Give every slide a distinct purpose.
{layout_notes}{data_note}
DOCUMENT EXCERPTS:
{excerpts}
"""
