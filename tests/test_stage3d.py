"""Offline checks for script reading and the cinematic stage."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.scriptread import active_viseme, even_words, viseme_for, with_script_tokens  # noqa: E402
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

    def test_script_spelling_replaces_bare_speech_tokens(self):
        heard = even_words("Hello GoGo", 1.0)
        shown = with_script_tokens("Hello! GoGo:", heard)
        self.assertEqual([w.text for w in shown], ["Hello!", "GoGo:"])
        self.assertEqual(shown[0].start, heard[0].start)
        # A split or a merge is left alone rather than pairing the wrong word.
        self.assertEqual(
            [w.text for w in with_script_tokens("One two three", heard)],
            ["Hello", "GoGo"],
        )


class StageFrameTests(unittest.TestCase):
    def test_frame_is_vertical_hd(self):
        words = even_words("Hello today", 1.0, start=0.2)
        frame = render_frame(0.4, "leela", "ee", 1, words, "Hello")
        self.assertEqual(frame.shape, (1920, 1080, 3))
        self.assertGreater(int(frame.mean()), 20)

    def test_a_long_lesson_is_kept_under_a_minute(self):
        from pipeline.stage3d import build_read
        lines = [{"who": "leela", "text": " ".join(["grape"] * 12), "scene": 1} for _ in range(18)]
        work = Path("/tmp/gogo-stage-long")
        cues, _voice, dur = build_read({"lines": lines}, work, speak=False)
        self.assertLessEqual(dur, 59.5)
        self.assertGreater(dur, 50)
        times = [w["start"] for c in cues for w in c["words"]]
        self.assertEqual(times, sorted(times))
        self.assertEqual(len(cues), 18)

    def test_a_question_leaves_a_beat(self):
        from pipeline.stage3d import build_read

        lines = [
            {"who": "leela", "text": "Yellow and blue make green.", "scene": 1},
            {"who": "gokul", "text": "Which colour is it?", "scene": 1},
            {"who": "leela", "text": "Green.", "scene": 1},
        ]
        cues, _voice, _dur = build_read({"lines": lines}, Path("/tmp/gogo-ask-gap"), speak=False)
        after_fact = cues[1]["start"] - cues[0]["end"]
        after_question = cues[2]["start"] - cues[1]["end"]
        self.assertGreater(after_question, after_fact + 0.2)

    def test_a_long_lesson_is_not_squeezed_into_a_short(self):
        from pipeline.stage3d import build_read
        lines = [{"who": "leela", "text": " ".join(["grape"] * 12), "scene": 1} for _ in range(20)]
        work = Path("/tmp/gogo-stage-wide")
        _cues, _voice, dur = build_read({"lines": lines}, work, speak=False, fit=False)
        self.assertGreater(dur, 70)

    def test_unknown_speaker_still_draws(self):
        from pipeline.scriptread import Word
        frame = render_frame(0.4, "teacher", "ee", 1, [Word("Hello", 0.2, 0.6, "oh")], "Hi")
        self.assertEqual(frame.shape, (1920, 1080, 3))

    def test_caption_stays_inside_the_side_margins(self):
        import numpy as np
        from PIL import Image, ImageDraw, ImageFont
        from pipeline.config import FONT_BOLD
        from pipeline.stage3d import H, MARGIN_L, MARGIN_R, W, _draw_words
        im = Image.new("RGB", (W, H), (0, 0, 0))
        draw = ImageDraw.Draw(im)
        font = ImageFont.truetype(str(FONT_BOLD), 52)
        words = even_words(
            "Which plate has more grapes if we count every single one on the table today please",
            4.0, start=0.2,
        )
        _draw_words(draw, words, 0.3, font)
        ys, xs = np.where(np.asarray(im)[:, :, 0] > 200)
        self.assertGreater(len(xs), 20)
        self.assertGreaterEqual(int(xs.min()), MARGIN_L - 4)
        self.assertLess(int(xs.max()), W - MARGIN_R + 6)
        self.assertGreaterEqual(int(ys.min()), int(H * 0.78))



class TitleNormTests(unittest.TestCase):
    def test_title_norm_ignores_spacing_and_case(self):
        self.assertEqual(_norm_title("  More,  Less "), _norm_title("more, less"))


if __name__ == "__main__":
    unittest.main()
