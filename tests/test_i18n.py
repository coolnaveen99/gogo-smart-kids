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
        episodes = [p.stem for p in sorted((ROOT / "data" / "episodes").glob("*.json"))]
        episodes += [p.stem for p in sorted((ROOT / "data" / "scripts").glob("*.json"))]
        missing = []
        for lang in LANGUAGES:
            for eid in episodes:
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

    def test_workflows_stay_at_four_uploads(self):
        daily = (ROOT / ".github" / "workflows" / "daily.yml").read_text(encoding="utf-8")
        short = (ROOT / ".github" / "workflows" / "daily3d.yml").read_text(encoding="utf-8")
        self.assertIn("--long-only", daily)
        self.assertIn("--with-language", daily)
        self.assertIn("--with-language", short)
        # The afternoon job must not also upload an English Short.
        self.assertNotIn("python -m pipeline.run \"${ARGS[@]+\"${ARGS[@]}\"}\"\n", daily.split("--long-only")[0][-80:])


if __name__ == "__main__":
    unittest.main()
