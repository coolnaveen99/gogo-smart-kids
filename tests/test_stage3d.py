"""Offline checks for script reading and the cinematic stage."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.scriptread import active_viseme, even_words, viseme_for  # noqa: E402
from pipeline.stage3d import render_frame  # noqa: E402
from pipeline.upload import _norm_title  # noqa: E402


class ScriptReadTests(unittest.TestCase):
    def test_visemes(self):
        self.assertEqual(viseme_for("go"), "oh")
        self.assertEqual(viseme_for("see"), "ee")
        self.assertEqual(viseme_for("map"), "ah")
        self.assertEqual(viseme_for("mmm"), "mm")
        self.assertEqual(viseme_for("f"), "ff")
        self.assertEqual(viseme_for("?"), "rest")

    def test_even_words_cover_the_line(self):
        words = even_words("Four is more.", 1.2, start=2.0)
        self.assertEqual([w.text for w in words], ["Four", "is", "more."])
        self.assertAlmostEqual(words[0].start, 2.0)
        self.assertGreater(words[-1].end, words[0].start)
        mid = (words[1].start + words[1].end) / 2
        self.assertEqual(active_viseme(words, mid), words[1].viseme)
        self.assertEqual(active_viseme(words, 0.0), "rest")


class StageFrameTests(unittest.TestCase):
    def test_frame_is_vertical_hd(self):
        words = even_words("Hello today", 1.0, start=0.2)
        frame = render_frame(0.4, "leela", "ee", 1, words, "Hello")
        self.assertEqual(frame.shape, (1920, 1080, 3))
        self.assertGreater(int(frame.mean()), 20)


class TitleNormTests(unittest.TestCase):
    def test_title_norm_ignores_spacing_and_case(self):
        self.assertEqual(_norm_title("  More,  Less "), _norm_title("more, less"))


if __name__ == "__main__":
    unittest.main()
