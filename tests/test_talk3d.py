"""Mouth shapes follow the words when Rhubarb is not installed."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

os.environ["RHUBARB_SKIP_DOWNLOAD"] = "1"
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.talk3d import mouths_from_words, shape_at  # noqa: E402


class MouthTests(unittest.TestCase):
    def test_open_mouth_only_while_that_word_is_said(self):
        cues = [{
            "who": "gobika",
            "words": [
                {"text": "Hello", "start": 0.4, "end": 0.9, "viseme": "oh"},
                {"text": "there", "start": 1.0, "end": 1.4, "viseme": "ee"},
            ],
        }]
        track = mouths_from_words(cues)
        self.assertEqual(shape_at(track, 0.5, "gobika"), "oh")
        self.assertEqual(shape_at(track, 1.2, "gobika"), "ee")
        self.assertEqual(shape_at(track, 0.2, "gobika"), "rest")
        self.assertEqual(shape_at(track, 0.5, "leela"), "rest")

    def test_saree_is_not_keyed_away(self):
        from pipeline.talk3d import _sprite

        sprite = _sprite("leela", "rest", 900)
        h, w = sprite.shape[:2]
        cloth = sprite[int(h * 0.48):int(h * 0.72), w // 2 - 8:w // 2 + 8]
        self.assertGreater(float(cloth[:, :, 3].mean()), 200)
        # Backdrop holes would be transparent. A keyed saree would not.
        self.assertLess(float((cloth[:, :, 3] < 32).mean()), 0.05)

    def test_only_the_speaker_mouth_moves(self):
        import numpy as np
        from pipeline.talk3d import render_frame

        rest = render_frame(3.0, "gobika", "rest", [], "", False)
        opened = render_frame(3.0, "gobika", "ah", [], "", False)
        diff = np.abs(rest.astype(np.int16) - opened.astype(np.int16)).max(axis=2) > 25
        h, w = diff.shape
        self.assertEqual((h, w), (1920, 1080))
        self.assertGreater(int(diff[:, : int(w * 0.42)].sum()), 40)
        self.assertLess(int(diff[:, int(w * 0.42):].sum()), 20)

    def test_wide_frame_is_landscape(self):
        from pipeline.talk3d import render_frame
        frame = render_frame(3.0, "leela", "oh", [], "", True)
        self.assertEqual(frame.shape, (1080, 1920, 3))


if __name__ == "__main__":
    unittest.main()
