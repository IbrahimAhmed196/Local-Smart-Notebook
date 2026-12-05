"""Slide geometry and renderer labels."""

SLIDE_W, SLIDE_H = 13.333, 7.5
MARGIN = 0.75
BODY_TOP, BODY_H = 1.8, 4.85
MAX_TABLE_ROWS_PER_SLIDE = 8
LABELS = {  # the few words the renderer adds itself
    "en": {
        "sources": "Sources",
        "footer": "Sources:",
        "page": "page",
        "pages": "pages",
        "cont": "(cont.)",
        "audience": "For:",
        "next_steps": "Next steps",
        "vs": "VS",
        "ai_image": "AI-generated illustration",
        "figure_from": "Figure from",
        "figure_from_doc": "Figure from a source document",
        "user_image": "User image",
    },
    "ar": {
        "sources": "\u0627\u0644\u0645\u0635\u0627\u062f\u0631",
        "footer": "\u0627\u0644\u0645\u0635\u0627\u062f\u0631:",
        "page": "\u0635\u0641\u062d\u0629",
        "pages": "\u0635\u0641\u062d\u0627\u062a",
        "cont": "(\u062a\u0627\u0628\u0639)",
        "audience": "\u0627\u0644\u062c\u0645\u0647\u0648\u0631:",
        "next_steps": "\u0627\u0644\u062e\u0637\u0648\u0627\u062a \u0627\u0644\u062a\u0627\u0644\u064a\u0629",
        "vs": "\u0645\u0642\u0627\u0628\u0644",
        "ai_image": "\u0631\u0633\u0645 \u062a\u0648\u0636\u064a\u062d\u064a \u0645\u064f\u0646\u0634\u064e\u0623 \u0628\u0627\u0644\u0630\u0643\u0627\u0621 \u0627\u0644\u0627\u0635\u0637\u0646\u0627\u0639\u064a",
        "figure_from": "\u0634\u0643\u0644 \u0645\u0646",
        "figure_from_doc": "\u0634\u0643\u0644 \u0645\u0646 \u0645\u0633\u062a\u0646\u062f \u0645\u0635\u062f\u0631\u064a",
        "user_image": "\u0635\u0648\u0631\u0629 \u0627\u0644\u0645\u0633\u062a\u062e\u062f\u0645",
    },
}
