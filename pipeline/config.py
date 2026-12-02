"""Channel constants. No secrets here."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
CUTOUTS = ASSETS / "cutouts"
FONTS = ASSETS / "fonts"
DATA = ROOT / "data"
SCRIPTS = DATA / "scripts"
OUT = ROOT / "out"

CHANNEL_ID = "UCPuF9N6npxcGVcYZUfb4e4w"
CHANNEL_TITLE = "GoGo Smart Kids"
CHANNEL_HANDLE = "@gogosmartkids"
CATEGORY_EDUCATION = "27"
PRIVACY_STATUS = "public"
DEFAULT_LANG = "en"
DEFAULT_AUDIO = "en-IN"

IST_START_HOUR = 7
GAP_MINUTES = 25
# Long-form length depends on the age band (see duration_ok).
LITTLE_LONG_MIN_S, LITTLE_LONG_MAX_S = 5 * 60, 8 * 60
BIG_LONG_MIN_S, BIG_LONG_MAX_S = 8 * 60, 12 * 60
LONG_MIN_S, LONG_MAX_S = BIG_LONG_MIN_S, BIG_LONG_MAX_S
SHORT_MIN_S, SHORT_MAX_S = 30, 40

# Conversational kids' pace (~130–150 wpm). Kid voices sit a little higher.
VOICES = {
    "leela": {"name": "en-IN-NeerjaNeural", "fallback": "en-IN-NeerjaExpressiveNeural", "rate": "+8%", "pitch": "+0Hz"},
    "gobika": {"name": "en-IN-NeerjaExpressiveNeural", "fallback": "en-IN-NeerjaNeural", "rate": "+8%", "pitch": "+6Hz"},
    "gokul": {"name": "en-IN-PrabhatNeural", "fallback": "en-IN-NeerjaNeural", "rate": "+8%", "pitch": "+8Hz"},
}
DISPLAY = {"leela": "Ms. Leela", "gobika": "Gobika", "gokul": "Gokul Raam"}

CREAM = (255, 246, 230)
CREAM_LITTLE = (255, 252, 200)
SKY_LITTLE = (110, 210, 255)
CHALK = (46, 110, 74)
CHALK_LITTLE = (30, 170, 130)
SUN = (250, 200, 60)
SUN_LITTLE = (255, 220, 40)
TEAL = (20, 150, 150)
TEAL_LITTLE = (0, 190, 180)
TOMATO = (220, 70, 55)
TOMATO_LITTLE = (255, 80, 70)
NAVY = (24, 48, 72)
WOOD = (166, 116, 70)
INK = (32, 28, 40)
WHITE = (255, 255, 255)

FONT_REG = FONTS / "Poppins-Regular.ttf"
FONT_BOLD = FONTS / "Poppins-Bold.ttf"

DESCRIPTION_FOOTER = (
    "\n\nGoGo Smart Kids — for kids, ages 2 to 10 (pre-school to Class 5). "
    "Gobika, Gokul Raam and Ms. Leela teach little learners and bigger kids, one idea at a time.\n"
    "Try science projects only with an adult. Characters and scenes are illustrated; "
    "narration is text-to-speech.\n"
    "https://www.youtube.com/@gogosmartkids"
)

CHANNEL_DESCRIPTION = (
    "GoGo Smart Kids is a study-help cartoon channel for ages 2 to 10 "
    "(pre-school to Class 5).\n\n"
    "Gobika, Gokul Raam and Ms. Leela make learning gentle and clear. "
    "Little learners (ages 2–5) enjoy colours, numbers 1–10, ABC and phonics, "
    "shapes, animals and sounds, body parts, fruits and vegetables, day and night, "
    "weather, and good habits. Bigger kids (ages 6–10) explore simple, safe science "
    "experiments with step-by-step explanations, easy maths, geography, history "
    "and the solar system.\n\n"
    "English first. Try science projects only with an adult. "
    "Characters and scenes are illustrated; narration is text-to-speech.\n"
    "https://www.youtube.com/@gogosmartkids"
)
