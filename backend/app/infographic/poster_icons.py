"""Flat, outlined SVG pictograms for the summary poster (no fonts, no network, no image model).

Each icon lives on a 64x64 canvas and uses four classes styled in summary.css:
  .s  dark outline      .a  main accent fill      .b  second accent fill      .w  white fill
`pick_icon` chooses one deterministically from the item's own words (title first), so
"Solar" gets a sun and "Bus" a bus. Unknown topics rotate through generic icons.
"""
from __future__ import annotations

import re

from markupsafe import Markup

_ICONS: dict[str, str] = {
    "sun": '<circle class="s a" cx="32" cy="32" r="11"/><path class="s" d="M32 7v8M32 49v8M7 32h8M49 32h8M14 14l6 6M44 44l6 6M50 14l-6 6M20 44l-6 6"/>',
    "wind": '<path class="s" d="M6 24h32a8 8 0 1 0-8-8"/><path class="s" d="M6 35h42a8 8 0 1 1-8 8"/><path class="s" d="M6 46h18"/>',
    "drop": '<path class="s a" d="M32 6C32 6 14 27 14 40a18 18 0 0 0 36 0C50 27 32 6 32 6z"/><path class="s" d="M23 42a9 9 0 0 0 8 9"/>',
    "bolt": '<path class="s a" d="M37 5L13 37h15l-4 22 27-33H36z"/>',
    "flame": '<path class="s a" d="M32 5c2 11 15 16 15 33a15 15 0 0 1-30 0c0-9 4-13 9-17 0 6 3 8 5 8 0-8-3-16 1-24z"/><path class="s b" d="M32 57a8 8 0 0 1-8-8c0-6 6-8 8-14 2 6 8 8 8 14a8 8 0 0 1-8 8z"/>',
    "atom": '<ellipse class="s" cx="32" cy="32" rx="27" ry="10"/><ellipse class="s" cx="32" cy="32" rx="27" ry="10" transform="rotate(60 32 32)"/><ellipse class="s" cx="32" cy="32" rx="27" ry="10" transform="rotate(120 32 32)"/><circle class="s a" cx="32" cy="32" r="6"/>',
    "coin": '<circle class="s a" cx="32" cy="32" r="25"/><circle class="s w" cx="32" cy="32" r="17"/><path class="s" d="M32 21v22M38 26c-1-3-12-4-12 1s12 3 12 9-11 5-13 1"/>',
    "car": '<path class="s a" d="M6 40l5-15a7 7 0 0 1 7-5h28a7 7 0 0 1 7 5l5 15v10H6z"/><path class="s w" d="M16 37l3-10h26l3 10z"/><circle class="s b" cx="19" cy="50" r="6"/><circle class="s b" cx="45" cy="50" r="6"/>',
    "bus": '<rect class="s a" x="7" y="10" width="50" height="40" rx="8"/><rect class="s w" x="12" y="16" width="17" height="14" rx="3"/><rect class="s w" x="35" y="16" width="17" height="14" rx="3"/><path class="s" d="M7 38h50"/><circle class="s b" cx="19" cy="52" r="5"/><circle class="s b" cx="45" cy="52" r="5"/>',
    "bike": '<circle class="s w" cx="15" cy="43" r="11"/><circle class="s w" cx="49" cy="43" r="11"/><path class="s a" d="M15 43l12-21h16l6 21M27 22l9 21H15M23 15h9"/>',
    "train": '<rect class="s a" x="13" y="6" width="38" height="42" rx="9"/><rect class="s w" x="19" y="13" width="26" height="15" rx="3"/><circle class="s b" cx="24" cy="38" r="3.5"/><circle class="s b" cx="40" cy="38" r="3.5"/><path class="s" d="M20 48l-7 10M44 48l7 10"/>',
    "person": '<circle class="s a" cx="32" cy="18" r="11"/><path class="s b" d="M10 58c0-15 9-23 22-23s22 8 22 23z"/>',
    "chart": '<path class="s" d="M9 7v48h48"/><rect class="s a" x="16" y="32" width="10" height="23" rx="2"/><rect class="s b" x="30" y="19" width="10" height="36" rx="2"/><rect class="s a" x="44" y="11" width="10" height="44" rx="2"/>',
    "bulb": '<path class="s a" d="M32 5a19 19 0 0 0-11 34c2 2 3 4 3 8h16c0-4 1-6 3-8A19 19 0 0 0 32 5z"/><path class="s" d="M24 53h16M27 59h10"/>',
    "rocket": '<path class="s a" d="M32 5c11 7 15 19 13 34H19C17 24 21 12 32 5z"/><circle class="s w" cx="32" cy="26" r="6"/><path class="s b" d="M19 38l-9 9 10-2zM45 38l9 9-10-2z"/><path class="s" d="M26 45l6 13 6-13"/>',
    "eye": '<path class="s w" d="M3 32C11 17 21 11 32 11s21 6 29 21c-8 15-18 21-29 21S11 47 3 32z"/><circle class="s a" cx="32" cy="32" r="11"/><circle cx="32" cy="32" r="4.5" fill="#1f2a44"/>',
    "cloud": '<path class="s a" d="M17 49a13 13 0 0 1-1-26 15 15 0 0 1 29 2 11 11 0 0 1 2 24z"/>',
    "lock": '<rect class="s a" x="11" y="28" width="42" height="29" rx="7"/><path class="s" d="M20 28v-7a12 12 0 0 1 24 0v7"/><circle cx="32" cy="42" r="4.5" fill="#1f2a44"/>',
    "clock": '<circle class="s a" cx="32" cy="32" r="26"/><circle class="s w" cx="32" cy="32" r="18"/><path class="s" d="M32 19v14l10 6"/>',
    "gear": '<circle cx="32" cy="32" r="25" fill="none" stroke="#1f2a44" stroke-width="8" stroke-dasharray="7 7.2"/><circle class="s a" cx="32" cy="32" r="19"/><circle class="s w" cx="32" cy="32" r="8"/>',
    "leaf": '<path class="s a" d="M9 55C6 28 23 9 55 9c2 29-12 48-39 46z"/><path class="s" d="M9 55C23 41 34 30 45 19"/>',
    "globe": '<circle class="s a" cx="32" cy="32" r="25"/><ellipse class="s" cx="32" cy="32" rx="10" ry="25"/><path class="s" d="M7 32h50M12 19h40M12 45h40"/>',
    "factory": '<path class="s a" d="M7 57V28l15 8V28l15 8V19h21v38z"/><rect class="s b" x="42" y="6" width="9" height="13"/><path class="s" d="M19 57v-9M32 57v-9M45 57v-9"/>',
    "shield": '<path class="s a" d="M32 5l21 8v16c0 15-9 25-21 30C20 54 11 44 11 29V13z"/><path class="s w" d="M21 31l8 8 14-15"/>',
    "book": '<path class="s a" d="M32 13c-7-5-16-6-25-4v42c9-2 18-1 25 4z"/><path class="s b" d="M32 13c7-5 16-6 25-4v42c-9-2-18-1-25 4z"/>',
    "target": '<circle class="s w" cx="32" cy="32" r="25"/><circle class="s a" cx="32" cy="32" r="17"/><circle class="s w" cx="32" cy="32" r="8"/><circle cx="32" cy="32" r="3" fill="#1f2a44"/>',
    "flag": '<path class="s" d="M13 59V7"/><path class="s a" d="M13 9h36l-9 12 9 12H13z"/>',
    "server": '<rect class="s a" x="7" y="7" width="50" height="17" rx="5"/><rect class="s b" x="7" y="26" width="50" height="17" rx="5"/><rect class="s a" x="7" y="45" width="50" height="13" rx="5"/><circle cx="17" cy="15.5" r="2.6" fill="#1f2a44"/><circle cx="17" cy="34.5" r="2.6" fill="#1f2a44"/><circle cx="17" cy="51.5" r="2.6" fill="#1f2a44"/>',
    "database": '<path class="s a" d="M10 14v36c0 5 10 8 22 8s22-3 22-8V14"/><ellipse class="s a" cx="32" cy="14" rx="22" ry="8"/><path class="s" d="M10 32c0 5 10 8 22 8s22-3 22-8"/>',
    "magnifier": '<path class="s" stroke-width="6" d="M40 40l16 16"/><circle class="s w" cx="27" cy="27" r="18"/><circle class="s a" cx="27" cy="27" r="10"/>',
    "calendar": '<rect class="s w" x="7" y="12" width="50" height="46" rx="7"/><path class="s a" d="M7 27v-8a7 7 0 0 1 7-7h36a7 7 0 0 1 7 7v8z"/><path class="s" d="M20 6v11M44 6v11"/><circle cx="21" cy="39" r="3" fill="#1f2a44"/><circle cx="32" cy="39" r="3" fill="#1f2a44"/><circle cx="43" cy="39" r="3" fill="#1f2a44"/><circle cx="21" cy="49" r="3" fill="#1f2a44"/>',
    "building": '<rect class="s a" x="13" y="7" width="38" height="50" rx="3"/><path class="s" d="M21 17h7M36 17h7M21 27h7M36 27h7M21 37h7M36 37h7"/><rect class="s b" x="26" y="45" width="12" height="12"/>',
    "star": '<path class="s a" d="M32 5l8 17 18 2-13 12 4 18-17-10-17 10 4-18L6 24l18-2z"/>',
}

# Order matters: more specific topics first. Matched at word starts, title before description.
_LEXICON: list[tuple[str, str]] = [
    ("sun", r"sun|solar|photovolt|daylight"),
    ("wind", r"wind|turbine|breeze"),
    ("atom", r"nuclear|atom|reactor|physics|quantum"),
    ("drop", r"hydro|water|river|rain|dam\b|ocean|flood"),
    ("flame", r"gas\b|fire|fuel|oil\b|coal|heat|burn|combust"),
    ("bus", r"bus\b|buses"),
    ("car", r"car\b|cars\b|auto|vehicle|driv|taxi"),
    ("bike", r"bike|bicycl|cycl"),
    ("train", r"metro|subway|tram|railway|trains?\b"),
    ("factory", r"factor|emission|co2|industr|pollut|carbon"),
    ("bolt", r"electric|power|energy|capacity|grid|battery|voltage|watt|gw\b|mw\b"),
    ("coin", r"cost|price|money|pay|budget|revenue|fee|salar|profit|cheap|expens|usd|dollar|financ"),
    ("leaf", r"green|eco|leaf|nature|plant|climate|sustainab|renewable"),
    ("person", r"walk|people|person|worker|employ|job|human|resident|user|team|staff|citizen|population"),
    ("lock", r"privacy|secur|lock|safe|password|encrypt|confidential"),
    ("cloud", r"cloud|api\b|online|internet|web|saas"),
    ("server", r"server|hardware|gpu|machine|computer|local|device|laptop"),
    ("database", r"database|storage|dataset|collect|record|archive"),
    ("rocket", r"deploy|launch|release|ship|rocket|introduc|publish|breakthrough"),
    ("eye", r"monitor|watch|observ|evaluat|review|inspect|test|detect|vision"),
    ("bulb", r"idea|model|train|learn|ai\b|intelligen|brain|think|insight|smart|innovat|conversation"),
    ("clock", r"time|hour|minute|duration|schedule|speed|latenc|wait|delay|fast|setup"),
    ("gear", r"process|engine|tool|config|prepar|pipeline|build|system|mechanis|automat|clean|workflow"),
    ("shield", r"protect|trust|valid|guarantee|complian|risk|reliab"),
    ("book", r"book|read|paper|document|note|guide|school|educat|study|studies|histor|theor"),
    ("target", r"goal|target|aim\b|objective|focus|mission"),
    ("flag", r"milestone|flag|achiev|win|beat|champion"),
    ("magnifier", r"search|find|discover|research|explor|analy|investigat"),
    ("calendar", r"calendar|date|year|month|decade"),
    ("building", r"building|office|organi[sz]ation|compan|city|cities|enterprise|government"),
    ("globe", r"globe|world|global|countr|region|international|national"),
    ("chart", r"data|chart|stat|metric|survey|measure|number|percent|rate\b|share"),
]
_COMPILED = [(name, re.compile(r"\b(?:" + pattern + ")", re.I)) for name, pattern in _LEXICON]
_FALLBACK = ["star", "bulb", "target", "flag", "magnifier", "gear"]
KIND_DEFAULT = {"process": "gear", "timeline": "clock", "comparison": "chart", "statistics": "chart"}


def pick_icon(texts: list[str], index: int = 0, default: str | None = None) -> str:
    """First lexicon hit scanning `texts` in order (pass the most specific text first)."""
    for text in texts:
        if not text:
            continue
        for name, rx in _COMPILED:
            if rx.search(text):
                return name
    return default or _FALLBACK[index % len(_FALLBACK)]


def icon_svg(name: str) -> Markup:
    body = _ICONS.get(name) or _ICONS["star"]
    return Markup(f'<svg class="pi pi-{name}" viewBox="0 0 64 64" aria-hidden="true" focusable="false">{body}</svg>')
