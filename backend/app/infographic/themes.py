"""Automatic topic-driven color palettes for infographics.

Selects one of 10 curated editorial palettes purely from the infographic's topic
and content (Arabic & English), with deterministic content-seeded variety for general topics.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ColorTheme:
    name: str
    hero_bg: str          # Dark rich primary hero background (AAA contrast with white text)
    hero_bg_2: str        # Mid gradient stop for hero banner
    accent: str           # Primary vibrant accent
    accent_2: str         # Secondary gradient accent
    accent_soft: str      # Soft tint for chips, badges, highlights
    paper_tint: str       # Subtle page background tint
    badge_dot: str        # Bright status dot in hero badge
    tones: tuple[str, str, str, str]          # 4 KPI card accent hexes
    bar_colors: tuple[str, ...]               # 8 chart bar hexes
    art_palette: str      # Color direction injected into local SD/SDXL illustration prompts

    @property
    def hero_rgb(self) -> str:
        h = self.hero_bg.lstrip("#")
        return f"{int(h[0:2], 16)}, {int(h[2:4], 16)}, {int(h[4:6], 16)}"

    @property
    def css_vars(self) -> str:
        return (
            f"--hero-bg:{self.hero_bg};"
            f"--hero-bg-2:{self.hero_bg_2};"
            f"--hero-rgb:{self.hero_rgb};"
            f"--accent:{self.accent};"
            f"--accent-2:{self.accent_2};"
            f"--accent-soft:{self.accent_soft};"
            f"--paper-tint:{self.paper_tint};"
            f"--badge-dot:{self.badge_dot};"
            f"--tone-1:{self.tones[0]};"
            f"--tone-2:{self.tones[1]};"
            f"--tone-3:{self.tones[2]};"
            f"--tone-4:{self.tones[3]};"
        )


THEMES: dict[str, ColorTheme] = {
    "emerald": ColorTheme(
        name="emerald",
        hero_bg="#092e24",
        hero_bg_2="#135e48",
        accent="#059669",
        accent_2="#10b981",
        accent_soft="#e3f9ef",
        paper_tint="#f4fbf7",
        badge_dot="#6ee7b7",
        tones=("#059669", "#0d9488", "#16a34a", "#0284c7"),
        bar_colors=("#059669", "#10b981", "#0d9488", "#16a34a", "#0284c7", "#65a30d", "#14b8a6", "#475569"),
        art_palette="deep forest green outlines, fresh emerald mint sage and warm cream",
    ),
    "ocean": ColorTheme(
        name="ocean",
        hero_bg="#0b2948",
        hero_bg_2="#13537a",
        accent="#0284c7",
        accent_2="#06b6d4",
        accent_soft="#e0f4fe",
        paper_tint="#f3f9fd",
        badge_dot="#7dd3fc",
        tones=("#0284c7", "#0891b2", "#2563eb", "#0d9488"),
        bar_colors=("#0284c7", "#06b6d4", "#2563eb", "#0891b2", "#0d9488", "#3b82f6", "#38bdf8", "#475569"),
        art_palette="deep ocean navy outlines, crisp sky blue aqua cyan and soft white",
    ),
    "violet": ColorTheme(
        name="violet",
        hero_bg="#1d1447",
        hero_bg_2="#3e2b87",
        accent="#7c3aed",
        accent_2="#4f46e5",
        accent_soft="#efeaff",
        paper_tint="#f7f5fd",
        badge_dot="#c4b5fd",
        tones=("#7c3aed", "#4f46e5", "#9333ea", "#0284c7"),
        bar_colors=("#7c3aed", "#6366f1", "#9333ea", "#4f46e5", "#0ea5e9", "#a855f7", "#ec4899", "#475569"),
        art_palette="deep indigo outlines, soft lavender electric violet periwinkle and crisp white",
    ),
    "sunset": ColorTheme(
        name="sunset",
        hero_bg="#3d1a10",
        hero_bg_2="#7c3318",
        accent="#ea580c",
        accent_2="#f59e0b",
        accent_soft="#fff0e5",
        paper_tint="#fdf8f4",
        badge_dot="#fdba74",
        tones=("#ea580c", "#d97706", "#e11d48", "#0d9488"),
        bar_colors=("#ea580c", "#f59e0b", "#e11d48", "#d97706", "#f97316", "#0d9488", "#8b5cf6", "#475569"),
        art_palette="warm dark umber outlines, sunset coral terracotta amber and warm cream",
    ),
    "crimson": ColorTheme(
        name="crimson",
        hero_bg="#3b1122",
        hero_bg_2="#751f40",
        accent="#e11d48",
        accent_2="#db2777",
        accent_soft="#ffe6ee",
        paper_tint="#fdf6f8",
        badge_dot="#fda4af",
        tones=("#e11d48", "#db2777", "#ea580c", "#7c3aed"),
        bar_colors=("#e11d48", "#ec4899", "#f43f5e", "#ea580c", "#8b5cf6", "#db2777", "#0d9488", "#475569"),
        art_palette="deep burgundy outlines, soft rose coral blush and warm ivory",
    ),
    "amber": ColorTheme(
        name="amber",
        hero_bg="#332209",
        hero_bg_2="#6b4812",
        accent="#d97706",
        accent_2="#b45309",
        accent_soft="#fef4de",
        paper_tint="#fcfaf3",
        badge_dot="#fcd34d",
        tones=("#d97706", "#b45309", "#059669", "#2563eb"),
        bar_colors=("#d97706", "#f59e0b", "#b45309", "#059669", "#ea580c", "#2563eb", "#0d9488", "#475569"),
        art_palette="rich dark bronze outlines, warm golden amber ochre and soft cream",
    ),
    "teal": ColorTheme(
        name="teal",
        hero_bg="#0a3038",
        hero_bg_2="#135a63",
        accent="#0d9488",
        accent_2="#0891b2",
        accent_soft="#e0f8f5",
        paper_tint="#f3fbfa",
        badge_dot="#5eead4",
        tones=("#0d9488", "#0891b2", "#059669", "#6366f1"),
        bar_colors=("#0d9488", "#14b8a6", "#0891b2", "#059669", "#0284c7", "#6366f1", "#f59e0b", "#475569"),
        art_palette="dark petrol teal outlines, soft turquoise seafoam aqua and crisp white",
    ),
    "cobalt": ColorTheme(
        name="cobalt",
        hero_bg="#0e1e45",
        hero_bg_2="#1e3a8a",
        accent="#2563eb",
        accent_2="#3b82f6",
        accent_soft="#e8f0fe",
        paper_tint="#f6f8fc",
        badge_dot="#93c5fd",
        tones=("#2563eb", "#0284c7", "#7c3aed", "#0d9488"),
        bar_colors=("#2563eb", "#3b82f6", "#0284c7", "#6366f1", "#0d9488", "#f59e0b", "#ec4899", "#475569"),
        art_palette="crisp dark navy outlines, royal blue soft cobalt sky and warm white",
    ),
    "plum": ColorTheme(
        name="plum",
        hero_bg="#31123b",
        hero_bg_2="#632575",
        accent="#a21caf",
        accent_2="#7e22ce",
        accent_soft="#fae8ff",
        paper_tint="#fcf7fd",
        badge_dot="#f0abfc",
        tones=("#a21caf", "#7e22ce", "#db2777", "#d97706"),
        bar_colors=("#a21caf", "#9333ea", "#db2777", "#7e22ce", "#e11d48", "#d97706", "#0284c7", "#475569"),
        art_palette="deep plum outlines, muted orchid mauve warm berry and soft cream",
    ),
    "slate": ColorTheme(
        name="slate",
        hero_bg="#111827",
        hero_bg_2="#273549",
        accent="#334155",
        accent_2="#0284c7",
        accent_soft="#eaeff6",
        paper_tint="#f7f9fb",
        badge_dot="#38bdf8",
        tones=("#334155", "#0284c7", "#0d9488", "#6366f1"),
        bar_colors=("#334155", "#0284c7", "#475569", "#0d9488", "#6366f1", "#0ea5e9", "#64748b", "#94a3b8"),
        art_palette="crisp charcoal graphite outlines, cool slate steel cyan accents and off-white",
    ),
}

THEME_NAMES: tuple[str, ...] = tuple(THEMES.keys())

# Topic keyword scoring: each domain maps Arabic & English topic keywords -> (primary_theme, secondary_theme)
_TOPIC_CLUSTERS: list[tuple[tuple[str, ...], tuple[str, str]]] = [
    (
        (
            "solar", "renewable", "environment", "climate", "sustainability", "sustainable", "recycling",
            "forest", "agriculture", "farming", "crop", "plant", "ecology", "greenhouse", "biodiversity",
            "clean energy", "carbon", "emission", "wildlife", "conservation",
            "طاقة متجددة", "شمسية", "بيئة", "مناخ", "استدامة", "زراعة", "غابات", "تدوير", "طبيعة", "نبات", "انبعاثات", "كربون",
        ),
        ("emerald", "teal"),
    ),
    (
        (
            "artificial intelligence", "machine learning", "neural", "deep learning", "llm", "robotics",
            "quantum", "algorithm", "cloud computing", "software", "programming", "developer", "code",
            "blockchain", "space", "satellite", "automation", "digital transformation", "startup",
            "ذكاء اصطناعي", "تعلم آلي", "خوارزميات", "برمجة", "برمجيات", "سحابي", "روبوت", "فضاء", "تقنية", "تكنولوجيا", "رقمي",
        ),
        ("violet", "ocean"),
    ),
    (
        (
            "health", "medical", "medicine", "hospital", "patient", "vaccine", "clinical", "disease",
            "heart", "nutrition", "food", "diet", "wellness", "therapy", "diagnosis", "nursing", "pharma", "surgery",
            "صحة", "طب", "طبي", "مستشفى", "مريض", "مرضى", "علاج", "دواء", "تغذية", "غذاء", "قلب", "وقاية", "لقاح", "جراحة",
        ),
        ("crimson", "plum"),
    ),
    (
        (
            "finance", "financial", "economy", "economic", "revenue", "profit", "budget", "banking", "bank",
            "investment", "stock", "market", "wealth", "commerce", "e-commerce", "retail", "sales", "pricing",
            "gdp", "inflation", "tax", "accounting", "real estate",
            "مال", "مالي", "اقتصاد", "إيرادات", "أرباح", "استثمار", "ميزانية", "بنوك", "بنك", "تجارة", "مبيعات", "تضخم", "عقارات", "ضرائب",
        ),
        ("amber", "cobalt"),
    ),
    (
        (
            "transport", "transportation", "traffic", "commute", "railway", "metro", "bus", "vehicle", "car",
            "automotive", "energy", "electricity", "power grid", "oil", "gas", "manufacturing", "factory",
            "construction", "industrial", "sport", "fitness",
            "نقل", "مواصلات", "مرور", "مترو", "حافلات", "قطار", "سيارات", "كهرباء", "وقود", "نفط", "غاز", "صناعة", "مصنع", "بناء", "رياضة",
        ),
        ("sunset", "amber"),
    ),
    (
        (
            "ocean", "marine", "water", "maritime", "shipping", "port", "hydro", "coastal", "sea", "river",
            "fisheries", "travel", "tourism", "airline", "aviation", "flight", "weather", "logistics",
            "محيط", "بحر", "مياه", "مائي", "نهر", "ملاحة", "ميناء", "شحن", "سياحة", "سفر", "طيران", "طقس", "لوجستيات",
        ),
        ("ocean", "cobalt"),
    ),
    (
        (
            "education", "university", "school", "student", "teacher", "learning", "curriculum", "history",
            "historical", "culture", "cultural", "literature", "art", "museum", "heritage", "philosophy",
            "language", "psychology", "society", "community", "media",
            "تعليم", "جامعة", "مدرسة", "طلاب", "معلم", "منهج", "تاريخ", "ثقافة", "أدب", "فن", "تراث", "فلسفة", "لغة", "مجتمع", "إعلام",
        ),
        ("plum", "amber"),
    ),
    (
        (
            "science", "scientific", "research", "laboratory", "chemistry", "physics", "biology", "genetics",
            "analytics", "statistics", "survey", "census", "smart city", "data science", "telecom",
            "علوم", "علمي", "بحث علمي", "مختبر", "كيمياء", "فيزياء", "أحياء", "جينات", "إحصاء", "استبيان", "مدينة ذكية", "اتصالات",
        ),
        ("teal", "violet"),
    ),
    (
        (
            "security", "cybersecurity", "cyber", "encryption", "privacy", "defense", "infrastructure", "server",
            "hardware", "architecture", "compliance", "audit", "governance", "law", "legal", "regulation", "policy",
            "أمن", "سيبراني", "تشفير", "خصوصية", "دفاع", "خوادم", "بنية تحتية", "حوكمة", "قانون", "تشريع", "سياسات", "مراجعة",
        ),
        ("slate", "cobalt"),
    ),
    (
        (
            "management", "project management", "leadership", "enterprise", "corporate", "organization",
            "workflow", "operations", "human resources", "recruitment", "engineering", "quality",
            "إدارة", "مشروع", "مشاريع", "قيادة", "مؤسسة", "شركات", "عمليات", "موارد بشرية", "توظيف", "هندسة", "جودة",
        ),
        ("cobalt", "teal"),
    ),
]


def _content_hash(seed_text: str) -> int:
    return int(hashlib.sha256(seed_text.encode("utf-8")).hexdigest()[:8], 16)


def choose_theme_name(
    title: str = "",
    subtitle: str = "",
    summary: str = "",
    items: list[Any] | None = None,
    plan_type: str = "",
) -> str:
    """Choose the color palette strictly from the content's topic (with smart content-hash variety)."""
    item_texts = []
    for it in (items or []):
        t = it.get("title", "") if isinstance(it, dict) else getattr(it, "title", "")
        d = it.get("description", "") if isinstance(it, dict) else getattr(it, "description", "")
        item_texts.append(f"{t} {d}")

    title_block = f"{title} {subtitle}".casefold()
    corpus = f"{title_block} {summary} {' '.join(item_texts)}".casefold()
    seed = _content_hash(f"{title}|{subtitle}|{summary[:160]}|{len(items or [])}|{plan_type}")

    scored: list[tuple[int, tuple[str, str]]] = []
    for keywords, pair in _TOPIC_CLUSTERS:
        # Title & subtitle matches carry 3x weight so the main topic drives the palette
        hits = sum(3 if kw in title_block else 1 for kw in keywords if kw in corpus)
        if hits > 0:
            scored.append((hits, pair))

    if scored:
        scored.sort(key=lambda x: x[0], reverse=True)
        top_score, (primary, secondary) = scored[0]
        candidates = [primary, primary, primary, secondary]
        if len(scored) > 1 and scored[1][0] >= max(2, top_score - 1):
            candidates.append(scored[1][1][0])
        return candidates[seed % len(candidates)]

    # General topic with no domain keyword match: deterministic hash across all 10 palettes
    return THEME_NAMES[seed % len(THEME_NAMES)]


def get_theme(name: str | None) -> ColorTheme:
    if name and name.strip().casefold() in THEMES:
        return THEMES[name.strip().casefold()]
    return THEMES["cobalt"]


def resolve_theme(plan: Any) -> ColorTheme:
    """Return the topic-selected ColorTheme for an InfographicPlan (or plan-like dict)."""
    plan_theme = plan.get("theme") if isinstance(plan, dict) else getattr(plan, "theme", None)
    if plan_theme and str(plan_theme).strip().casefold() in THEMES:
        return THEMES[str(plan_theme).strip().casefold()]
    name = choose_theme_name(
        title=(plan.get("title", "") if isinstance(plan, dict) else getattr(plan, "title", "")),
        subtitle=(plan.get("subtitle", "") if isinstance(plan, dict) else getattr(plan, "subtitle", "")),
        summary=(plan.get("summary", "") if isinstance(plan, dict) else getattr(plan, "summary", "")),
        items=(plan.get("items", []) if isinstance(plan, dict) else getattr(plan, "items", [])),
        plan_type=(plan.get("type", "") if isinstance(plan, dict) else getattr(plan, "type", "")),
    )
    return THEMES[name]
