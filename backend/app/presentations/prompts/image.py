"""Prompt for turning ONE finished slide into a text-to-image prompt (IMG-03).

The image model (SD-Turbo, IMG-04) runs with guidance_scale 0.0, so it does not follow negations: "no text" can make it
draw text. The prompt therefore says what IS in the picture and never what is not. The JSON schema is added by the
Ollama client, so this text only has to explain the job.
"""

from typing import Optional, Sequence

from app.presentations.schemas.images import ImageSpec
from app.presentations.schemas.slide_content import SlideContent

MAX_SCENE_WORDS = 35
MAX_POINTS = 5
MAX_POINT_CHARS = 160
LANGUAGE_NAMES = {"ar": "Arabic", "en": "English"}

IMAGE_PROMPT = """Write the picture prompt for ONE slide of a presentation. An image model will draw it.

PRESENTATION: {deck_title}
SLIDE TITLE: {title}
SLIDE POINTS:
{points}
{wanted}
RULES:
- "prompt": ONE English sentence of at most {max_words} words that describes a concrete scene, object or setting that
  illustrates the topic of the slide. Describe only what is visible. Write it in English even when the slide is not.
- Say what IS in the picture. Never use the words "no", "not" or "without": the image model ignores negations and may
  draw the very thing you forbid.
- Do not ask for words, letters, numbers, charts, diagrams, logos, screenshots or screens full of text: the model cannot
  draw them correctly.
- Do not show faces, close-ups of people, real people, brands or well-known characters. Use places, objects, nature,
  devices, symbols or small distant figures.
- Keep the picture calm and professional, suitable for a business or school presentation.
- "alt_text": one short sentence in {language_name} that says what the picture shows, for a reader who cannot see it.
{feedback}"""


def render_points(slide: SlideContent) -> str:
    """The slide's own words (subtitle, bullets, next steps), shortened, as a list for the prompt."""
    texts = [slide.subtitle or "", *(b.text for b in slide.bullets), *(b.text for b in slide.right_bullets)]
    texts += [b.text for b in slide.next_steps]
    lines = [f"- {text.strip()[:MAX_POINT_CHARS]}" for text in texts if text and text.strip()]
    return "\n".join(lines[:MAX_POINTS]) or "- (no points)"


def build_image_prompt(
    slide: SlideContent,
    *,
    deck_title: str,
    intent: Optional[ImageSpec],
    language: str,
    feedback: Sequence[str] = (),
) -> str:
    wanted = f"PICTURE WANTED BY THE OUTLINE: {intent.prompt}\n" if intent is not None and intent.prompt else ""
    correction = ""
    if feedback:
        correction = "\nPROMPT CORRECTION:\n- " + "\n- ".join(feedback) + "\nReturn the whole answer again.\n"
    return IMAGE_PROMPT.format(
        deck_title=deck_title,
        title=slide.title,
        points=render_points(slide),
        wanted=wanted,
        max_words=MAX_SCENE_WORDS,
        language_name=LANGUAGE_NAMES.get(language, "English"),
        feedback=correction,
    )
