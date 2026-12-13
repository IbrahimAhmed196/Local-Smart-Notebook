"""Image prompts for slides (IMG-03): choose the slides that get a picture and write the generator prompt for each.

Nothing is drawn or generated here. This module fills the ImageSpec of a finished slide (mode, prompt, alt_text,
placement); IMG-05 generates the file from `prompt` and sets `asset_id`, IMG-02 draws it.

Why the checks are strict: the image model (SD-Turbo, guidance_scale 0.0) ignores negations and reads only about 77
tokens, so a prompt must be short, in English and say only what is in the picture. A reply that breaks these rules is
sent back to the model once or twice with the exact problems (the GEN-04 pattern); if it still fails, the outline's own
description is used when it passes the same checks, and otherwise the slide simply has no picture. A picture is never
a reason to fail the deck.

`negative_prompt` is left empty on purpose: with guidance_scale 0.0 the model does not use it.
"""

import logging
import re
from collections.abc import Callable, Mapping, Sequence
from threading import Event
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from app.core.config import settings
from app.llm.cancellation import raise_if_cancelled
from app.llm.errors import LlmError, LlmInvalidOutputError
from app.presentations.prompts.image import MAX_SCENE_WORDS, build_image_prompt
from app.presentations.schemas.images import ImageSpec
from app.presentations.schemas.layouts import find_layout
from app.presentations.schemas.outline import PresentationOutlineResponse
from app.presentations.schemas.slide_content import PresentationContent, SlideContent

log = logging.getLogger(__name__)

IMAGE_MODE_GENERATE = "generate"
MAX_IMAGES = int(getattr(settings, "image_max_per_deck", 8))  # pictures per deck (each costs about a second of GPU time)
SIDES = ("right", "left")  # the pictures next to the text alternate between these
BASE_STYLE = "clean modern illustration, soft colors, high detail"  # added by code, so every picture has one look
MAX_PROMPT_TOKENS = 70  # CLIP reads 77 tokens; the rest is a margin for words that split into several tokens
TEMPERATURE = settings.slide_temperature
NUM_CTX = settings.presentation_num_ctx
MAX_ATTEMPTS = settings.slide_max_attempts

# Things the model draws badly or that must not appear. Matched as whole words, case-insensitive.
_NEGATION = re.compile(r"\b(?:no|not|without|never|avoid|free of)\b", re.IGNORECASE)
_UNDRAWABLE = re.compile(
    r"\b(?:text|words?|letters?|typography|numbers?|logos?|watermarks?|captions?|screenshots?|charts?|graphs?"
    r"|infographics?|diagrams?|faces?|portraits?|selfies?)\b",
    re.IGNORECASE,
)
# SD-Turbo is run without its safety checker, so a small word filter is the minimum guard.
_UNSAFE = re.compile(
    r"\b(?:nude|naked|nsfw|sexual|erotic|gore|blood|corpse|weapons?|guns?|violence|violent|explicit)\b",
    re.IGNORECASE,
)


class ImagePromptDraft(BaseModel):
    """What the LLM returns for ONE slide's picture."""

    prompt: str = Field(..., description="English scene description for the image generator")
    alt_text: Optional[str] = Field(None, description="What the picture shows, for a reader who cannot see it")

    @field_validator("prompt", mode="before")
    @classmethod
    def _prompt_text(cls, value):
        return "" if value is None else str(value)


# ------------------------------------------------------------------------------------------------------- checking


def _tokens(text: str) -> int:
    """A cheap, slightly pessimistic token count: every word and every punctuation mark."""
    return len(re.findall(r"\w+|[^\w\s]", text))


def clean_scene(text: str) -> str:
    """One line, no surrounding quotes or final full stop."""
    text = " ".join(str(text).split()).strip("\"'`“”‘’ ")
    return text.rstrip(".。").strip()


def check_scene(scene: str) -> list[str]:
    """The precise problems of a scene description (empty list = usable). The messages go back to the model."""
    if not scene:
        return ["The prompt is empty."]
    issues = []
    words = len(scene.split())
    if words > MAX_SCENE_WORDS:
        issues.append(f"The prompt has {words} words; use at most {MAX_SCENE_WORDS}.")
    elif _tokens(f"{scene}, {BASE_STYLE}") > MAX_PROMPT_TOKENS:
        issues.append("The prompt is too long for the image model; shorten it.")
    if any(ch.isalpha() and ord(ch) > 0x24F for ch in scene):
        issues.append("Write the prompt in English.")
    if _NEGATION.search(scene):
        issues.append('Do not use "no", "not" or "without": describe only what is in the picture.')
    found = sorted({m.group().lower() for m in _UNDRAWABLE.finditer(scene)})
    if found:
        issues.append(f"Remove {', '.join(found)} from the prompt: the image model cannot draw them correctly.")
    if _UNSAFE.search(scene):
        issues.append("Keep the picture suitable for a business or school presentation.")
    return issues


def slide_language(texts: Sequence[str]) -> str:
    """'ar' when most letters are Arabic, else 'en' (the language of alt_text)."""
    joined = " ".join(texts)
    arabic = len(re.findall(r"[\u0600-\u06ff]", joined))
    latin = len(re.findall(r"[A-Za-z]", joined))
    return "ar" if arabic > latin else "en"


# ----------------------------------------------------------------------------------------------- one slide's prompt


def _spec(scene: str, alt_text: Optional[str], intent: Optional[ImageSpec]) -> ImageSpec:
    return ImageSpec(
        mode=IMAGE_MODE_GENERATE,
        prompt=f"{scene}, {BASE_STYLE}",
        alt_text=alt_text,
        placement=intent.placement if intent is not None else None,  # the layout checks it when the deck is drawn
    )


def generate_image_spec(
    client,
    slide: SlideContent,
    intent: Optional[ImageSpec],
    *,
    deck_title: str,
    language: str,
    cancel_event: Event | None = None,
) -> tuple[Optional[ImageSpec], list[str]]:
    """(ImageSpec, notes) for the slide, or (None, notes) when no usable prompt was written.

    `notes` explain what the code had to do (a fallback, or why there is no picture); the caller adds them to the
    slide's warnings. Cancellation propagates."""
    feedback: list[str] = []
    problems: list[str] = []
    for attempt in range(1, MAX_ATTEMPTS + 1):
        raise_if_cancelled(cancel_event)
        prompt = build_image_prompt(slide, deck_title=deck_title, intent=intent, language=language, feedback=feedback)
        try:
            answer = client.generate_json(
                prompt, ImagePromptDraft, temperature=TEMPERATURE, num_ctx=NUM_CTX, cancel_event=cancel_event
            )
        except LlmError as exc:
            raise_if_cancelled(cancel_event)
            problems = [f"the model call failed ({exc})"]
            if isinstance(exc, LlmInvalidOutputError) and attempt < MAX_ATTEMPTS:
                feedback = [str(exc)]
                continue
            break
        scene = clean_scene(answer.prompt)
        problems = check_scene(scene)
        if not problems:
            return _spec(scene, answer.alt_text, intent), []
        feedback = problems

    reason = "; ".join(problems) or "no answer"
    fallback = clean_scene(intent.prompt) if intent is not None and intent.prompt else ""
    if fallback and not check_scene(fallback):
        return _spec(fallback, None, intent), [f"The image prompt was taken from the outline ({reason})."]
    return None, [f"No image prompt could be written, so the slide has no picture ({reason})."]


# ----------------------------------------------------------------------------------------------------- the whole deck


def _can_show(slide: SlideContent) -> bool:
    """The layout can draw a picture, the slide is real content, and it has no picture of its own yet."""
    layout = find_layout(slide.layout_type)
    if layout is None or not layout.supports_image or slide.is_placeholder:
        return False
    return slide.image is None or not slide.image.wanted


FILL_LAYOUTS = ("title", "bullet_points")  # the layouts that get a picture even when the outline did not ask for one


def _spread(candidates: list[int], count: int) -> list[int]:
    """`count` of the candidates, evenly spread over the deck (so the pictures are not all at the start)."""
    if count <= 0 or not candidates:
        return []
    if count >= len(candidates):
        return list(candidates)
    step = len(candidates) / count
    return [candidates[int(k * step + step / 2)] for k in range(count)]


def pick_image_slides(
    deck: PresentationContent, intents: Mapping[int, Optional[ImageSpec]], max_images: int = MAX_IMAGES
) -> list[int]:
    """Indexes (into deck.slides) of the slides that get a picture, in deck order.

    A slide is picked when the outline asked for a generated picture and its final layout can draw one (a layout may have
    changed since the outline). A small language model often asks for few pictures or none, so a new deck is filled up to
    `max_images` pictures on the slides that can show one (empty slides excluded), spread over the deck; the title slide is always a
    candidate, so that `image_mode: generate` never silently produces nothing. A resumed deck that already has generated
    pictures is left as it is."""
    picked = [
        index
        for index, slide in enumerate(deck.slides)
        if _can_show(slide)
        and (intents.get(slide.slide_number) is not None)
        and intents[slide.slide_number].mode == IMAGE_MODE_GENERATE
    ][:max_images]
    generated = any(slide.image is not None and slide.image.mode == IMAGE_MODE_GENERATE for slide in deck.slides)
    if generated:  # a resumed deck already has its generated pictures and needs no fill
        return picked
    candidates = [
        index
        for index, slide in enumerate(deck.slides)
        if index not in picked and slide.layout_type in FILL_LAYOUTS and _can_show(slide)
        and (slide.layout_type == "title" or slide.bullets)  # an empty slide gets no picture
    ]
    target = min(max_images, len(candidates) + len(picked))
    return sorted(picked + _spread(candidates, target - len(picked)))


def add_image_specs(
    deck: PresentationContent,
    outline: PresentationOutlineResponse,
    *,
    client,
    max_images: int = MAX_IMAGES,
    on_progress: Optional[Callable[[int, int], None]] = None,
    cancel_event: Event | None = None,
) -> PresentationContent:
    """A copy of `deck` whose chosen slides carry an ImageSpec with its generator prompt."""
    intents = {item.slide_number: item.image_intent for item in outline.slides}
    chosen = pick_image_slides(deck, intents, max_images)
    if not chosen:
        return deck
    language = slide_language(
        [deck.presentation_title, *(s.title for s in deck.slides), *(b.text for s in deck.slides for b in s.bullets)]
    )
    slides = list(deck.slides)
    sides = 0  # pictures placed beside the text so far: right, left, right ...
    for done, index in enumerate(chosen, start=1):
        raise_if_cancelled(cancel_event)
        slide = slides[index]
        spec, notes = generate_image_spec(
            client, slide, intents.get(slide.slide_number),
            deck_title=deck.presentation_title, language=language, cancel_event=cancel_event,
        )
        warnings = [f"Slide {slide.slide_number} ('{slide.title}'): {note}" for note in notes]
        spec = spec or slide.image
        layout = find_layout(slide.layout_type)
        if spec is not None and layout is not None and set(SIDES) <= set(layout.image_placements):
            if spec.placement not in ("top", "full", "background"):  # a deliberate placement of the outline stays
                spec = spec.model_copy(update={"placement": SIDES[sides % len(SIDES)]})
            sides += 1
        slides[index] = slide.model_copy(update={"image": spec, "warnings": [*slide.warnings, *warnings]})
        if on_progress:
            on_progress(done, len(chosen))
    return deck.model_copy(update={"slides": slides})
