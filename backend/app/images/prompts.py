"""Image prompts from slide content (tracker task IMG-03).

Asks the local Ollama model for a short visual prompt, validates it, retries
with feedback, and falls back to a plain template so a slide never blocks.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass

from .generator import OLLAMA_HOST, OLLAMA_MODEL

# One fixed suffix keeps the whole deck visually consistent.
STYLE_SUFFIX = os.getenv(
    "IMAGE_STYLE",
    "flat vector illustration, clean modern style, soft blue and teal colors, bright, no text",
)
MAX_PROMPT_WORDS = 45  # CLIP reads ~77 tokens, so keep prompts short
IMAGE_KINDS = {"title", "bullets"}  # slide kinds that get a picture
BANNED = re.compile(r"\b(chart|graph|diagram|infographic|table|statistic|percent|percentage|logo|label|caption)s?\b|%|\d", re.I)


@dataclass
class SlideInfo:
    index: int          # 0-based position in the deck
    kind: str           # title | bullets | other | sources
    title: str
    text: str = ""      # body text used to describe the slide


def pick_image_slides(slides: list[SlideInfo], max_images: int | None = None) -> list[SlideInfo]:
    chosen = [s for s in slides if s.kind in IMAGE_KINDS]
    return chosen[:max_images] if max_images else chosen


def clip_words(text: str, limit: int = MAX_PROMPT_WORDS) -> str:
    words = text.replace("\n", " ").split()
    return " ".join(words[:limit]).strip(" ,.")


def validate_prompt_json(data) -> list[str]:
    """Return a list of problems (empty list = valid)."""
    if not isinstance(data, dict):
        return ["Reply must be a JSON object."]
    problems = []
    prompt, alt = data.get("prompt"), data.get("alt_text")
    if not isinstance(prompt, str) or not prompt.strip():
        problems.append('"prompt" must be a non-empty string.')
    else:
        n = len(prompt.split())
        if n < 4 or n > MAX_PROMPT_WORDS:
            problems.append(f'"prompt" must be 4 to {MAX_PROMPT_WORDS} words (got {n}).')
        if BANNED.search(prompt):
            problems.append('"prompt" must not mention charts, tables, numbers, labels or text; describe a scene.')
    if not isinstance(alt, str) or not (5 <= len(alt.strip()) <= 160):
        problems.append('"alt_text" must be a sentence of 5 to 160 characters.')
    return problems


def fallback_prompt(info: SlideInfo, topic: str = "") -> dict:
    subject = topic or info.title if info.kind == "title" else info.title
    return {
        "prompt": clip_words(f"{subject}, wide scene"),
        "alt_text": f"Illustration for the slide '{info.title}'.",
    }


SYSTEM = (
    "You write prompts for a text-to-image model that illustrates presentation slides. "
    "Reply with JSON only: {\"prompt\": \"...\", \"alt_text\": \"...\"}. "
    f"The prompt is ONE visual scene of at most {MAX_PROMPT_WORDS} words: concrete objects, setting, mood. "
    "Never mention charts, graphs, tables, numbers, percentages, labels, logos or written text. "
    "alt_text is one plain sentence describing the picture for a screen reader."
)


def ask_ollama(messages, model: str = OLLAMA_MODEL, host: str = OLLAMA_HOST, timeout: int = 180) -> str:
    body = json.dumps(
        {"model": model, "messages": messages, "stream": False, "format": "json",
         "options": {"temperature": 0.3}}
    ).encode("utf-8")
    req = urllib.request.Request(f"{host}/api/chat", data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))["message"]["content"]


def build_prompt(info: SlideInfo, topic: str = "", use_llm: bool = True, attempts: int = 3, ask=ask_ollama) -> dict:
    """Return {"prompt", "alt_text", "source"}; the style suffix is already appended."""
    result, source = None, "fallback"
    if use_llm:
        user = (
            f"Deck topic: {topic or info.title}\nSlide type: {info.kind}\n"
            f"Slide title: {info.title}\nSlide text: {info.text[:600]}"
        )
        messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]
        for _ in range(attempts):
            try:
                raw = ask(messages)
                data = json.loads(raw)
            except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, KeyError):
                break  # model unreachable or not JSON: use the fallback
            problems = validate_prompt_json(data)
            if not problems:
                result, source = data, "llm"
                break
            messages += [
                {"role": "assistant", "content": raw},
                {"role": "user", "content": "Fix these problems and reply with JSON only: " + " ".join(problems)},
            ]
    if result is None:
        result = fallback_prompt(info, topic)
    return {
        "prompt": f"{clip_words(result['prompt'])}, {STYLE_SUFFIX}",
        "alt_text": result["alt_text"].strip(),
        "source": source,
    }
