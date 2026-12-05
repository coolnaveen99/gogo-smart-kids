"""Topic keywords, license filter, drawn fallback, and card placement."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

os.environ["RHUBARB_SKIP_DOWNLOAD"] = "1"
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.topicart import (  # noqa: E402
    _license_ok, credits_paragraph, draw_icon, keyword_for_line, label_for,
    paint_topic, pop_alpha, reset_credits, topic_box,
)


class KeywordTests(unittest.TestCase):
    def test_authored_visual_wins(self):
        self.assertEqual(
            keyword_for_line({"text": "The Sun is huge.", "visual": "mercury"}),
            "mercury",
        )

    def test_named_body_beats_theme_fallback(self):
        self.assertEqual(
            keyword_for_line({"text": "Like Mercury. It zips around the Sun in just eighty eight days."}),
            "mercury",
        )

    def test_newtons_cannon(self):
        self.assertEqual(
            keyword_for_line({"text": "Isaac Newton imagined a cannon on a very tall mountain.", "point": "Newton's cannon"}),
            "newtons-cannon",
        )

    def test_inherits_when_no_topic(self):
        self.assertEqual(
            keyword_for_line({"text": "Even me and my pencil?"}, previous="gravity"),
            "gravity",
        )

    def test_space_theme_fallback(self):
        self.assertEqual(
            keyword_for_line({"text": "Hi everyone, welcome back!"}, theme="space", title="Why Don't Planets Fall Into the Sun?"),
            "solar-system",
        )

    def test_orbits_script_covers_key_ideas(self):
        import json
        script = json.loads((ROOT / "data" / "scripts" / "t_long_orbits.json").read_text(encoding="utf-8"))
        prev = None
        slugs = []
        for line in script["lines"]:
            slug = keyword_for_line(line, previous=prev, theme=script.get("theme") or "", title=script.get("title") or "")
            slugs.append(slug)
            prev = slug or prev
        self.assertIn("sun", slugs)
        self.assertIn("earth", slugs)
        self.assertIn("mercury", slugs)
        self.assertIn("neptune", slugs)
        self.assertIn("gravity", slugs)
        self.assertIn("orbit", slugs)
        self.assertIn("newtons-cannon", slugs)
        self.assertIn("ellipse", slugs)
        self.assertIn("space-station", slugs)
        self.assertTrue(all(slugs))


class LicenseTests(unittest.TestCase):
    def test_allows_pd_and_cc_by(self):
        self.assertTrue(_license_ok("Public domain"))
        self.assertTrue(_license_ok("CC BY 4.0"))
        self.assertTrue(_license_ok("CC0"))
        self.assertTrue(_license_ok("Pd-NASA"))

    def test_skips_sharealike_and_nc(self):
        self.assertFalse(_license_ok("CC BY-SA 4.0"))
        self.assertFalse(_license_ok("CC BY-NC 3.0"))


class DrawAndPaintTests(unittest.TestCase):
    def test_draw_icon_always_returns_rgb(self):
        im = draw_icon("orbit")
        self.assertEqual(im.mode, "RGB")
        self.assertGreaterEqual(im.size[0], 400)

    def test_pop_alpha_eases_in(self):
        a0, s0 = pop_alpha(0.0, 0.0)
        a1, s1 = pop_alpha(0.40, 0.0)
        self.assertGreater(a1, a0)
        self.assertAlmostEqual(a1, 1.0, places=3)
        self.assertAlmostEqual(s1, 1.0, places=3)
        self.assertLess(s0, s1)

    def test_card_stays_out_of_caption_band(self):
        import numpy as np
        for wide, size in ((True, (1920, 1080)), (False, (1080, 1920))):
            frame = np.zeros((size[1], size[0], 3), dtype=np.uint8)
            x, y, cw, ch = topic_box(wide, size[0], size[1])
            caption_y = int(size[1] * (0.82 if wide else 0.69))
            self.assertLess(y + ch, caption_y - 20)
            if not wide:
                self.assertGreaterEqual(y, int(size[1] * 0.15))
            painted = paint_topic(frame, draw_icon("sun"), wide=wide, label="The Sun", alpha=1.0)
            self.assertEqual(painted.shape, frame.shape)
            # something was drawn inside the box
            crop = painted[y:y + ch, x:x + cw]
            self.assertGreater(float(crop.mean()), 5)

    def test_credits_skip_drawn_only(self):
        reset_credits()
        from pipeline import topicart
        topicart._credits_run.append({"slug": "orbit", "kind": "drawn", "source": "GoGo Smart Kids"})
        self.assertEqual(credits_paragraph(), "")
        topicart._credits_run.append({
            "slug": "earth", "kind": "photo", "source": "NASA",
            "license": "public domain", "author": "NASA", "title": "Earth",
            "page": "https://images.nasa.gov/details/AS17-148-22727",
        })
        text = credits_paragraph()
        self.assertIn("Image credits:", text)
        self.assertIn("NASA", text)
        self.assertIn("public domain", text)


    def test_false_match_slugs_are_draw_only(self):
        from pipeline.topicart import DRAW_ONLY, resolve_image
        # These keywords previously fetched the wrong NASA/Commons photo
        # (Mars "Home Plate", Saturn "Daphnis Waves", Lunar Flashlight, etc.).
        for slug in ("plate", "wave", "flashlight", "leaf", "magnet", "atom", "lightning", "eye"):
            self.assertIn(slug, DRAW_ONLY)
        image, credit = resolve_image("plate", allow_net=True)
        self.assertEqual(credit.get("kind"), "drawn")

    def test_heart_is_drawn_not_fetched(self):
        from pipeline.topicart import DRAW_ONLY, resolve_image
        self.assertIn("heart", DRAW_ONLY)
        # A leftover NASA "Heart of Darkness" photo must not be used.
        from pipeline import topicart
        dest = topicart.CACHE_REPO / "heart.jpg"
        prior = dest.read_bytes() if dest.is_file() else None
        store_prior = topicart._load_credit_store()
        heart_credit = store_prior.get("heart")

        def _restore():
            store = topicart._load_credit_store()
            if heart_credit is None:
                store.pop("heart", None)
            else:
                store["heart"] = heart_credit
            topicart.CREDITS_FILE.write_text(__import__("json").dumps(store, indent=2) + "\n", encoding="utf-8")
            if prior is None:
                if dest.is_file():
                    dest.unlink()
            else:
                dest.write_bytes(prior)

        self.addCleanup(_restore)
        Image.new("RGB", (40, 40), (1, 2, 3)).save(dest)
        topicart._save_credit("heart", {
            "kind": "photo", "source": "NASA", "license": "public domain",
            "title": "Heart of Darkness", "nasa_id": "PIA14389",
        })
        image, credit = resolve_image("heart", allow_net=True)
        self.assertEqual(credit.get("kind"), "drawn")
        arr = np.array(image)
        self.assertFalse(bool((arr == (1, 2, 3)).all()))
        # Red heart icon should be present.
        self.assertGreater(int(((arr[:, :, 0] > 150) & (arr[:, :, 1] < 80)).sum()), 100)


if __name__ == "__main__":
    unittest.main()
