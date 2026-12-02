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
PRIVACY_STATUS = "private"  # stay private until Naveen reviews the pilot
DEFAULT_LANG = "en"
DEFAULT_AUDIO = "en-IN"

# 1 long + 1 Short per IST day, after this hour.
IST_START_HOUR = 7
GAP_MINUTES = 25
LONG_MIN_S, LONG_MAX_S = 8 * 60, 12 * 60
SHORT_MIN_S, SHORT_MAX_S = 45, 60

VOICES = {
    "leela": {"name": "en-IN-NeerjaNeural", "fallback": "en-IN-NeerjaExpressiveNeural", "rate": "-8%", "pitch": "+0Hz"},
    "gobika": {"name": "en-IN-NeerjaExpressiveNeural", "fallback": "en-IN-NeerjaNeural", "rate": "-5%", "pitch": "+2Hz"},
    "gokul": {"name": "en-IN-PrabhatNeural", "fallback": "en-IN-NeerjaNeural", "rate": "-5%", "pitch": "+3Hz"},
}
DISPLAY = {"leela": "Ms. Leela", "gobika": "Gobika", "gokul": "Gokul Raam"}

CREAM = (255, 246, 230)
CHALK = (46, 110, 74)
SUN = (250, 200, 60)
TEAL = (20, 150, 150)
TOMATO = (220, 70, 55)
NAVY = (24, 48, 72)
WOOD = (166, 116, 70)
INK = (32, 28, 40)
WHITE = (255, 255, 255)

FONT_REG = FONTS / "Poppins-Regular.ttf"
FONT_BOLD = FONTS / "Poppins-Bold.ttf"

DESCRIPTION_FOOTER = (
    "\n\nGoGo Smart Kids — study help for ages 6–12. "
    "Gobika, Gokul Raam and Ms. Leela explain one school idea in each video.\n"
    "Try science projects only with an adult. Characters and scenes are illustrated; "
    "narration is text-to-speech.\n"
    "https://www.youtube.com/@gogosmartkids"
)
