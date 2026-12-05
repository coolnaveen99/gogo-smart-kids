"""Optional Indian-language voice-over, free on GitHub.

Off by default. The daily jobs stay English-only unless
GOGO_LANGUAGE_ROTATION=1 is set and the command is passed --with-language.

The spoken script, title and description are translated. On-screen captions
and the uploaded subtitle track stay English, timed to the language audio.
No translated subtitle track is uploaded.

Rotation starts 6 December 2026: Tamil, Hindi, Telugu, Kannada, Malayalam,
Bengali, Marathi, Gujarati, Urdu, then back to Tamil. Voices are the free
edge-tts Indian Neural voices.
"""
from __future__ import annotations

import json
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from pipeline.config import DATA, DESCRIPTION_FOOTER

IST = timezone(timedelta(hours=5, minutes=30))
I18N = DATA / "i18n"
LANGUAGE_START = date(2026, 12, 6)

LANGUAGES: list[dict] = [
    {"code": "ta", "name": "Tamil", "native": "தமிழ்", "locale": "ta-IN"},
    {"code": "hi", "name": "Hindi", "native": "हिन्दी", "locale": "hi-IN"},
    {"code": "te", "name": "Telugu", "native": "తెలుగు", "locale": "te-IN"},
    {"code": "kn", "name": "Kannada", "native": "ಕನ್ನಡ", "locale": "kn-IN"},
    {"code": "ml", "name": "Malayalam", "native": "മലയാളം", "locale": "ml-IN"},
    {"code": "bn", "name": "Bengali", "native": "বাংলা", "locale": "bn-IN"},
    {"code": "mr", "name": "Marathi", "native": "मराठी", "locale": "mr-IN"},
    {"code": "gu", "name": "Gujarati", "native": "ગુજરાતી", "locale": "gu-IN"},
    {"code": "ur", "name": "Urdu", "native": "اردو", "locale": "ur-IN"},
]

# Female + male neural voices in each locale. Pitch stays in a human range,
# matching the English Indian voices.
_VOICE_PAIRS = {
    "ta": ("ta-IN-PallaviNeural", "ta-IN-ValluvarNeural"),
    "hi": ("hi-IN-SwaraNeural", "hi-IN-MadhurNeural"),
    "te": ("te-IN-ShrutiNeural", "te-IN-MohanNeural"),
    "kn": ("kn-IN-SapnaNeural", "kn-IN-GaganNeural"),
    "ml": ("ml-IN-SobhanaNeural", "ml-IN-MidhunNeural"),
    "bn": ("bn-IN-TanishaaNeural", "bn-IN-BashkarNeural"),
    "mr": ("mr-IN-AarohiNeural", "mr-IN-ManoharNeural"),
    "gu": ("gu-IN-DhwaniNeural", "gu-IN-NiranjanNeural"),
    "ur": ("ur-IN-GulNeural", "ur-IN-SalmanNeural"),
}


def language_by_code(code: str) -> dict:
    for item in LANGUAGES:
        if item["code"] == code:
            return item
    raise SystemExit(f"Unknown language code {code!r}. Use one of: {', '.join(l['code'] for l in LANGUAGES)}")


def language_rotation_enabled() -> bool:
    """Indian-language uploads stay off unless GOGO_LANGUAGE_ROTATION is explicitly on."""
    return os.environ.get("GOGO_LANGUAGE_ROTATION", "").strip().lower() in ("1", "true", "yes", "on")


def language_for(when: date | datetime | None = None) -> dict:
    """Language of the IST calendar day, starting with Tamil on LANGUAGE_START."""
    if when is None:
        when = datetime.now(IST)
    if isinstance(when, datetime):
        when = when.astimezone(IST).date()
    days = (when - LANGUAGE_START).days
    return LANGUAGES[days % len(LANGUAGES)]


def voices_for_lang(code: str) -> dict:
    if code not in _VOICE_PAIRS:
        raise SystemExit(f"No edge-tts Indian voices configured for {code}")
    female, male = _VOICE_PAIRS[code]
    return {
        "leela": {"name": female, "fallback": male, "rate": "-6%", "pitch": "+0Hz", "volume": "+0%"},
        "gobika": {"name": female, "fallback": male, "rate": "-8%", "pitch": "+4Hz", "volume": "+0%"},
        "gokul": {"name": male, "fallback": female, "rate": "-8%", "pitch": "+3Hz", "volume": "+0%"},
    }


def translation_path(episode_id: str, code: str) -> Path:
    return I18N / code / f"{episode_id}.json"


def load_translation(episode_id: str, code: str) -> dict:
    path = translation_path(episode_id, code)
    if not path.is_file():
        raise SystemExit(
            f"No {code} translation for {episode_id} at {path}. "
            "Add data/i18n/{language}/{episode}.json (free, in-repo) before publishing."
        )
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SystemExit(f"Translation {path} must be a JSON object")
    return data


def _overlay_lines(original: list[dict], translated: list[dict]) -> list[dict]:
    if len(translated) != len(original):
        raise SystemExit(
            f"Translation has {len(translated)} lines, script has {len(original)}. They must match one-for-one."
        )
    out = []
    for src, dst in zip(original, translated):
        spoken = (dst.get("text") or "").strip()
        if not spoken:
            raise SystemExit("A translated line is empty")
        item = dict(src)
        item["caption"] = (src.get("text") or "").strip()
        item["text"] = spoken
        if dst.get("who") and dst.get("who") != src.get("who"):
            # Keep the original speaker so the English lip-sync / layout stay consistent.
            pass
        out.append(item)
    return out


def apply_translation(ep: dict, script: dict | None, lang: dict, *, kind: str) -> dict:
    """Copy of ep/script with spoken lines in `lang`, English kept on each line as caption."""
    source = dict(script or {})
    for key in (
        "id", "band", "theme", "title", "title_on_screen", "youtube_title",
        "short_title", "description", "safety", "playlists", "tags", "lines", "short_lines",
        "series",
    ):
        if key not in source and ep.get(key) is not None:
            source[key] = ep[key]
    trans = load_translation(str(ep.get("id") or source.get("id")), lang["code"])
    out = {**ep, **source}
    for field in ("title", "title_on_screen", "youtube_title", "short_title", "description"):
        if trans.get(field):
            out[field] = trans[field]
    if kind == "short":
        original = list(source.get("short_lines") or source.get("lines") or [])
        translated = list(trans.get("short_lines") or trans.get("lines") or [])
    else:
        original = list(source.get("lines") or [])
        translated = list(trans.get("lines") or [])
    out["lines"] = _overlay_lines(original, translated)
    out["lang"] = lang["code"]
    out["lang_name"] = lang["name"]
    out["voices"] = voices_for_lang(lang["code"])
    desc = (out.get("description") or "").rstrip()
    # Keep the English safety footer, plus a one-line language label.
    stamp = f"\n\n{lang['native']} ({lang['name']}) version. Subtitles are in English."
    if DESCRIPTION_FOOTER.strip() not in desc:
        out["description"] = desc + stamp + DESCRIPTION_FOOTER
    else:
        out["description"] = desc + stamp
    # YouTube titles must stay unique and under 100 characters.
    title = (out.get("youtube_title") or out.get("short_title") or out.get("title") or "").strip()
    marker = f" | {lang['native']}"
    if marker.strip() not in title and lang["native"] not in title:
        title = (title + marker).strip()
    out["youtube_title"] = title[:100]
    if kind == "short":
        short = (out.get("short_title") or out.get("title") or "").strip()
        if lang["native"] not in short:
            short = (short + marker).strip()
        out["short_title"] = short[:100]
    return out


def english_caption_text(item: dict) -> str:
    return (item.get("caption") or item.get("text") or "").strip()
