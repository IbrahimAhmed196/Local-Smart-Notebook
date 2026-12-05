"""Review and repair the text produced by the slide writer using its layout budget."""

import re

from app.presentations.schemas.layouts import LayoutSpec
from app.presentations.schemas.slide_content import Bullet, SlideContentDraft


def _bullet_text(text: str) -> str:
    return text.strip().lstrip("•").strip()


def _bullet_key(text: str) -> str:
    return " ".join(text.split()).casefold()


def _fit_text(text: str, char_limit: int, word_limit: int | None = None) -> str:
    """Keep a prefix of complete sentences or words. Drop an unfit first word."""
    matches = list(re.finditer(r"\S+", text))
    if len(text) <= char_limit and (word_limit is None or len(matches) <= word_limit):
        return text
    fitting = [word for word in matches[:word_limit] if word.end() <= char_limit]
    if not fitting:
        return ""
    for word in reversed(fitting):
        if word.group().endswith((".", "!", "?", "؟", "。", "！", "？")):
            return text[:word.end()]
    end = fitting[-1].end()
    return text[:end] + ("…" if end < char_limit else "")


def review_text(title: str, draft: SlideContentDraft, spec: LayoutSpec) -> tuple[SlideContentDraft, list[str]]:
    """Return the deterministic repair and the precise problems that prompted it."""
    right_min, right_max = (spec.min_bullets, spec.max_bullets) if spec.columns == 2 else (0, 0)
    groups = (
        ("bullets", spec.min_bullets, spec.max_bullets),
        ("right_bullets", right_min, right_max),
        ("next_steps", 0, spec.max_next_steps),
    )
    problems: list[str] = []
    subtitle = (draft.subtitle or "").strip()
    total = len(title) + len(subtitle) + sum(
        len(_bullet_text(bullet.text)) for field, _, _ in groups for bullet in getattr(draft, field)
    )
    if total > spec.max_slide_chars:
        problems.append(f"The title, subtitle and bullets have {total} characters combined, maximum {spec.max_slide_chars}")
    if len(subtitle) > spec.max_subtitle_chars:
        problems.append(f"The subtitle has {len(subtitle)} characters, maximum {spec.max_subtitle_chars}")

    remaining = max(0, spec.max_slide_chars - len(title))
    subtitle = _fit_text(subtitle, min(remaining, spec.max_subtitle_chars))
    remaining -= len(subtitle)
    update: dict[str, str | list[Bullet] | None] = {"subtitle": subtitle or None}
    seen: dict[str, str] = {}
    kept_keys: set[str] = set()
    for field, minimum, maximum in groups:
        raw: list[Bullet] = getattr(draft, field)
        kept: list[Bullet] = []
        update[field] = kept
        if len(raw) > maximum:
            noun = "entry" if len(raw) == 1 else "entries"
            problems.append(f"'{field}' has {len(raw)} {noun}, maximum {maximum}")
        if not maximum:
            continue

        unique_count = 0
        for index, bullet in enumerate(raw, start=1):
            label = f"Bullet {index} in '{field}'"
            text = _bullet_text(bullet.text)
            key = _bullet_key(text)
            if not key:
                problems.append(f"{label} is empty")
                continue
            if key in seen:
                problems.append(f"{label} duplicates {seen[key]}")
                continue
            seen[key] = label
            unique_count += 1
            words = len(text.split())
            if words > spec.max_words_per_bullet:
                problems.append(f"{label} has {words} words, maximum {spec.max_words_per_bullet}")
            if len(text) > spec.max_bullet_chars:
                problems.append(f"{label} has {len(text)} characters, maximum {spec.max_bullet_chars}")
            if len(kept) == maximum:
                continue
            fitted = _fit_text(text, min(remaining, spec.max_bullet_chars), spec.max_words_per_bullet)
            fitted_key = _bullet_key(fitted)
            if fitted and fitted_key not in kept_keys:
                kept.append(bullet.model_copy(update={"text": fitted}))
                kept_keys.add(fitted_key)
                remaining -= len(fitted)

        if unique_count < minimum:
            noun = "bullet" if unique_count == 1 else "bullets"
            problems.append(f"'{field}' has only {unique_count} {noun} after removing blanks and duplicates, minimum {minimum}")
        elif len(kept) < minimum:
            problems.append(f"After fitting, '{field}' has only {len(kept)} bullets, minimum {minimum}")

    return draft.model_copy(update=update), problems
