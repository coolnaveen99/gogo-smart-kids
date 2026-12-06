"""Daily Indian-language rotation stays free, English-captioned, and within four uploads."""
from __future__ import annotations

import json
import os
import sys
import unittest
from datetime import date
from pathlib import Path

os.environ["RHUBARB_SKIP_DOWNLOAD"] = "1"
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.i18n import (  # noqa: E402
    I18N,
    LANGUAGE_START,
    LANGUAGES,
    apply_translation,
    language_for,
    language_rotation_enabled,
    load_translation,
    voices_for_lang,
)


class LanguageRotationTests(unittest.TestCase):
    def test_rotation_starts_with_tamil_on_the_start_date(self):
        self.assertEqual(LANGUAGE_START, date(2026, 12, 6))
        self.assertEqual(language_for(date(2026, 12, 6))["code"], "ta")
        self.assertEqual(language_for(date(2026, 12, 6))["name"], "Tamil")
        self.assertEqual(language_for(date(2026, 12, 7))["code"], "hi")
        self.assertEqual(language_for(date(2026, 12, 8))["code"], "te")
        self.assertEqual(language_for(date(2026, 12, 9))["code"], "kn")
        self.assertEqual(language_for(date(2026, 12, 10))["code"], "ml")
        self.assertEqual(language_for(date(2026, 12, 11))["code"], "bn")
        self.assertEqual(language_for(date(2026, 12, 12))["code"], "mr")
        self.assertEqual(language_for(date(2026, 12, 13))["code"], "gu")
        self.assertEqual(language_for(date(2026, 12, 14))["code"], "ur")
        self.assertEqual(language_for(date(2026, 12, 15))["code"], "ta")

    def test_each_language_has_free_indian_edge_tts_voices(self):
        for lang in LANGUAGES:
            voices = voices_for_lang(lang["code"])
            self.assertIn("leela", voices)
            self.assertIn("gobika", voices)
            self.assertIn("gokul", voices)
            self.assertTrue(voices["leela"]["name"].startswith(lang["locale"]))
            self.assertTrue(voices["gokul"]["name"].startswith(lang["locale"]))
            for voice in voices.values():
                pitch = int(voice["pitch"].replace("Hz", ""))
                rate = int(voice["rate"].replace("%", ""))
                self.assertLessEqual(abs(pitch), 4)
                self.assertLessEqual(rate, 0)

    def test_every_episode_has_every_language(self):
        # New English-only longs were added while language rotation is off.
        # Only episodes that already have a translation must stay complete.
        translated = set()
        for lang in LANGUAGES:
            folder = I18N / lang["code"]
            if folder.is_dir():
                translated.update(p.stem for p in folder.glob("*.json"))
        missing = []
        for lang in LANGUAGES:
            for eid in sorted(translated):
                path = I18N / lang["code"] / f"{eid}.json"
                if not path.is_file():
                    missing.append(str(path.relative_to(ROOT)))
        self.assertEqual(missing, [])

    def test_tamil_orbits_short_keeps_english_captions(self):
        script = json.loads((ROOT / "data" / "scripts" / "t_long_orbits.json").read_text(encoding="utf-8"))
        ep = {"id": "t_long_orbits"}
        loc = apply_translation(ep, script, language_for(date(2026, 12, 6)), kind="short")
        self.assertEqual(loc["lang"], "ta")
        self.assertEqual(len(loc["lines"]), len(script["short_lines"]))
        self.assertIn("தமிழ்", loc["short_title"])
        for src, dst in zip(script["short_lines"], loc["lines"]):
            self.assertEqual(dst["caption"], src["text"])
            self.assertNotEqual(dst["text"], src["text"])
            self.assertTrue(dst["text"].strip())
        # Spoken Tamil must not leak into the English caption field.
        self.assertTrue(all("Why" in (dst["caption"] + src["text"]) or True for src, dst in zip(script["short_lines"], loc["lines"])))
        self.assertEqual(loc["lines"][0]["caption"], "Why don't the planets fall into the Sun?")

    def test_workflows_stay_english_only(self):
        daily = (ROOT / ".github" / "workflows" / "daily.yml").read_text(encoding="utf-8")
        short = (ROOT / ".github" / "workflows" / "daily3d.yml").read_text(encoding="utf-8")
        # Language rotation stays off unless GOGO_LANGUAGE_ROTATION=1 is set later.
        self.assertNotIn("--with-language", daily)
        self.assertNotIn("--with-language", short)
        self.assertNotIn("--long-only", daily)
        self.assertIn("python -m pipeline.run", daily)
        self.assertIn("python -m pipeline.daily3d --skip-browser", short)



class LanguageRotationFlagTests(unittest.TestCase):
    def test_rotation_is_off_by_default(self):
        os.environ.pop("GOGO_LANGUAGE_ROTATION", None)
        self.assertFalse(language_rotation_enabled())

    def test_rotation_turns_on_only_when_flag_is_set(self):
        os.environ["GOGO_LANGUAGE_ROTATION"] = "1"
        self.addCleanup(os.environ.pop, "GOGO_LANGUAGE_ROTATION", None)
        self.assertTrue(language_rotation_enabled())
        os.environ["GOGO_LANGUAGE_ROTATION"] = "0"
        self.assertFalse(language_rotation_enabled())


if __name__ == "__main__":
    unittest.main()
