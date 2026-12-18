"""
Caption styles
==============
Each style decides the font, colours, size, where captions sit, how many words
show at once and how the spoken word is highlighted. Fonts are bundled in
assets/fonts (SIL Open Font License), so captions look the same on Windows,
Linux and Mac.

Colours are ASS colours: &HAABBGGRR (alpha, blue, green, red).
"""

import sys
from pathlib import Path


def fonts_dir():
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / "assets" / "fonts"


STYLES = {
    # name: settings
    "bold": {
        "label": "Bold pop (yellow word)",
        "font": "Anton", "size": 0.080, "upper": True,
        "text": "&H00FFFFFF", "hl": "&H0000FFFF", "outline": "&H00000000",
        "back": "&H80000000", "border": 1, "outline_w": 0.10, "shadow_w": 0.05,
        "pos": "low", "max_words": 3, "pop": True, "hl_mode": "color",
    },
    "one_word": {
        "label": "One word at a time (big, centre)",
        "font": "Anton", "size": 0.120, "upper": True,
        "text": "&H00FFFFFF", "hl": "&H0000E5FF", "outline": "&H00000000",
        "back": "&H80000000", "border": 1, "outline_w": 0.10, "shadow_w": 0.06,
        "pos": "middle", "max_words": 1, "pop": True, "hl_mode": "color",
    },
    "boxed": {
        "label": "White box (clean)",
        "font": "Poppins ExtraBold", "size": 0.060, "upper": False,
        "text": "&H00111111", "hl": "&H00D05B6D", "outline": "&H00FFFFFF",
        "back": "&H00FFFFFF", "border": 3, "outline_w": 0.22, "shadow_w": 0,
        "pos": "low", "max_words": 4, "pop": False, "hl_mode": "color",
    },
    "karaoke": {
        "label": "Karaoke fill (for songs)",
        "font": "Poppins ExtraBold", "size": 0.064, "upper": False,
        "text": "&H00FFFFFF", "hl": "&H0037AFD4", "outline": "&H00000000",
        "back": "&H80000000", "border": 1, "outline_w": 0.09, "shadow_w": 0.04,
        "pos": "low", "max_words": 6, "pop": False, "hl_mode": "karaoke",
    },
    "gospel": {
        "label": "Gospel gold (church, worship)",
        "font": "Poppins Bold", "size": 0.058, "upper": False,
        "text": "&H00F2F2F2", "hl": "&H0037AFD4", "outline": "&H00102030",
        "back": "&H90000000", "border": 1, "outline_w": 0.07, "shadow_w": 0.05,
        "pos": "low", "max_words": 6, "pop": False, "hl_mode": "color",
    },
    "gamer": {
        "label": "Gamer neon (green glow)",
        "font": "Bebas Neue", "size": 0.095, "upper": True,
        "text": "&H00FFFFFF", "hl": "&H0014FF39", "outline": "&H00401000",
        "back": "&H00000000", "border": 1, "outline_w": 0.12, "shadow_w": 0,
        "pos": "low", "max_words": 3, "pop": True, "hl_mode": "glow",
    },
    "minimal": {
        "label": "Minimal subtitle (small, bottom)",
        "font": "Poppins Bold", "size": 0.045, "upper": False,
        "text": "&H00FFFFFF", "hl": "&H00FFFFFF", "outline": "&H00000000",
        "back": "&H70000000", "border": 1, "outline_w": 0.08, "shadow_w": 0.05,
        "pos": "bottom", "max_words": 8, "pop": False, "hl_mode": "none",
    },
}

DEFAULT = "bold"


def get(name):
    return STYLES.get(name or DEFAULT, STYLES[DEFAULT])


def choices():
    return {k: v["label"] for k, v in STYLES.items()}
