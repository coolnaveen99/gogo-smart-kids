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
        face = diff[int(h * 0.25): int(h * 0.7), int(w * 0.2): int(w * 0.8)]
        self.assertGreater(int(face.sum()), 40)
        self.assertLess(int(diff[:40, :40].sum()), 15)

    def test_the_camera_moves_in_on_the_speaker(self):
        import numpy as np
        from pipeline.talk3d import render_frame

        gobika = render_frame(1.0, "gobika", "rest", [], "", False)
        leela = render_frame(1.0, "leela", "rest", [], "", False)
        diff = np.abs(gobika.astype(np.int16) - leela.astype(np.int16)).max(axis=2) > 18
        self.assertGreater(int(diff[500:1500].sum()), 5000)

    def test_the_cast_shifts_weight_over_time(self):
        import numpy as np
        from pipeline.talk3d import render_frame

        early = render_frame(0.2, "leela", "rest", [], "", False)
        later = render_frame(1.4, "leela", "rest", [], "", False)
        diff = np.abs(early.astype(np.int16) - later.astype(np.int16)).max(axis=2) > 18
        self.assertGreater(int(diff.sum()), 800)

    def test_wide_frame_is_landscape(self):
        from pipeline.talk3d import render_frame
        frame = render_frame(3.0, "leela", "oh", [], "", True)
        self.assertEqual(frame.shape, (1080, 1920, 3))

    def test_mouth_eases_and_does_not_slam_open(self):
        from pipeline.talk3d import blend_open

        track = [{"start": 0.2, "end": 0.9, "shape": "ah"}]
        shape, mid = blend_open(track, 0.55, 1.0)
        self.assertEqual(shape, "ah")
        self.assertGreater(mid, 0.45)
        self.assertLess(mid, 0.75)
        _, edge = blend_open(track, 0.18, 1.0)
        self.assertLess(edge, 0.25)
        _, quiet = blend_open(track, 0.55, 0.0)
        self.assertLess(quiet, mid)
        _, shut = blend_open([{"start": 0.2, "end": 0.9, "shape": "rest"}], 0.55, 1.0)
        self.assertEqual(shut, 0.0)

    def test_eyes_stay_still_when_the_mouth_opens(self):
        import numpy as np
        from pipeline.talk3d import _keyed, _lips_only

        rest = _keyed("leela", "rest")
        layer = _lips_only(rest, _keyed("leela", "ah"))
        ys = np.where(rest[:, :, 3] > 32)[0]
        y0, y1 = int(ys.min()), int(ys.max())
        eyes = layer[y0:y0 + int((y1 - y0) * 0.12), :, 3]
        self.assertEqual(int(eyes.max()), 0)
        self.assertGreater(int(layer[:, :, 3].max()), 0)


class LessonScriptTests(unittest.TestCase):
    def test_colour_lesson_names_the_objects_in_order(self):
        import json
        from pipeline.lessonscript import precise_lines

        ep = json.loads((ROOT / "data" / "episodes_retired" / "science_mix_colours.json").read_text(encoding="utf-8"))
        lines = precise_lines(ep)
        text = " ".join(line["text"] for line in lines)
        self.assertIn("yellow and blue paint", text)
        self.assertIn("mixing plate", text)
        self.assertIn("paper", text)
        self.assertIn("Yellow and blue make green", text)
        self.assertLess(text.lower().count("guess first, then mix"), 4)
        self.assertEqual(lines[0]["who"], "leela")
        self.assertTrue(lines[0]["text"].startswith("Watch."))
        self.assertIn("Mix Colours", lines[0]["text"])
        self.assertIn("Step 1", lines[2]["text"])
        self.assertIn("blue bottle", text)
        self.assertIn("pour the blue", text)
        self.assertIn("pour the yellow", text)
        self.assertIn("empty plate", text)
        self.assertIn("turned green", text)
        self.assertNotIn("We set out", text)
        self.assertIn("Say it with me", text)
        self.assertNotIn("yes, or no", text.lower())

    def test_a_shot_is_one_real_action(self):
        from pipeline.shotprompt import shot_prompt

        prompt = shot_prompt(
            {"title_on_screen": "Shapes All Around Us"},
            {"who": "gokul", "text": "Like this clock!"},
        )
        low = prompt.lower()
        self.assertIn("clock", low)
        self.assertIn("close-up", low)
        self.assertIn("natural window light", low)
        self.assertIn("wooden table", low)
        self.assertIn("chalkboard", low)
        self.assertIn("real prop", low)
        self.assertIn("in their hands", low)
        self.assertIn("no diagram", low)
        self.assertIn("no second mouth", low)
        self.assertIn("no cartoon", low)
        self.assertIn("gokul", low)
        mix = shot_prompt(
            {"id": "science_mix_colours", "title_on_screen": "Mix Colours", "scenes": [
                {"still_prompt": "Set shows: yellow and blue paint, mixing plate, paper."},
            ]},
            {"who": "gobika", "text": "I pour the blue into the empty plate."},
        )
        self.assertIn("mixing plate", mix)
        self.assertIn("no others", mix)

    def test_pixar_generator_is_used_when_present(self):
        import os
        import subprocess
        import textwrap
        from pathlib import Path
        from pipeline.pixar import backend, try_pixar

        os.environ.pop("WAN_HOME", None)
        os.environ.pop("SADTALKER_HOME", None)
        os.environ.pop("PIXAR_CMD", None)
        self.assertIsNone(backend())
        tool = Path("/tmp/gogo-pixar-fake.py")
        tool.write_text(textwrap.dedent("""
            import sys, subprocess
            out = sys.argv[sys.argv.index("--out") + 1]
            subprocess.check_call(["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=0x2244aa:s=320x568:d=0.4", "-pix_fmt", "yuv420p", out], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        """), encoding="utf-8")
        os.environ["PIXAR_CMD"] = f"{sys.executable} {tool}"
        try:
            dest = Path("/tmp/gogo-pixar-out.mp4")
            work = Path("/tmp/gogo-pixar-work")
            made = try_pixar(
                {"title_on_screen": "Shapes"},
                [{"who": "gokul", "text": "Like this clock!"}],
                dest, work, speak=False,
            )
            self.assertIsNotNone(made)
            self.assertTrue(dest.is_file())
            info = subprocess.run(["ffmpeg", "-i", str(dest)], capture_output=True, text=True)
            self.assertIn("1080x1920", info.stderr)
        finally:
            os.environ.pop("PIXAR_CMD", None)

    def test_kids_voices_stay_in_a_human_range(self):
        from pipeline.config import VOICES
        from pipeline.scriptread import spoken_clauses
        from pipeline.tts import voices_for

        for voice in VOICES.values():
            pitch = int(voice["pitch"].replace("Hz", ""))
            rate = int(voice["rate"].replace("%", ""))
            self.assertLessEqual(abs(pitch), 4)
            self.assertLessEqual(rate, 0)
            self.assertEqual(voice["volume"], "+0%")
        little = voices_for("little")
        self.assertLess(int(little["gobika"]["rate"].replace("%", "")), int(VOICES["gobika"]["rate"].replace("%", "")))
        self.assertEqual(spoken_clauses("Watch. I pour the blue."), ["Watch.", "I pour the blue."])
        self.assertEqual(spoken_clauses("Like this clock!"), ["Like this clock!"])

    def test_watched_series_is_remembered(self):
        from pipeline.learn import best_series, scores_for

        scores = scores_for(
            [{"video_id": "a", "series": "Count with GoGo"}, {"video_id": "b", "series": "Count with GoGo"}],
            {"a": 10, "b": 30},
        )
        self.assertEqual(scores["Count with GoGo"], 20)
        self.assertEqual(best_series(), "")

    def test_only_the_3d_cast_may_upload(self):
        from pipeline.daily3d import upload_allowed

        self.assertTrue(upload_allowed("talk3d"))
        self.assertTrue(upload_allowed("scene"))
        self.assertFalse(upload_allowed("stage"))
        self.assertFalse(upload_allowed("kenburns"))
        self.assertFalse(upload_allowed("auto"))

    def test_a_lesson_is_refused_when_the_picture_does_not_change(self):
        import json
        from pipeline.witness import steps_look_different

        ep = json.loads((ROOT / "data" / "episodes_retired" / "science_mix_colours.json").read_text(encoding="utf-8"))
        self.assertIsNone(steps_look_different(ep))
        self.assertIsNone(steps_look_different({"id": "talk", "lines": [{"who": "leela", "text": "Hello"}]}))

    def test_caption_highlights_the_spoken_word(self):
        import numpy as np
        from pipeline.scriptread import Word
        from pipeline.talk3d import render_frame

        words = [Word("circle", 0.2, 0.8, "ee")]
        frame = render_frame(0.4, "leela", "rest", words, "", False)
        band = frame[int(frame.shape[0] * 0.62): int(frame.shape[0] * 0.80)]
        gold = (band[:, :, 0] > 230) & (band[:, :, 1] > 180) & (band[:, :, 1] < 240) & (band[:, :, 2] < 90)
        self.assertGreater(int(gold.sum()), 20)
        # The spoken word sits on a dark rounded plate so it stays readable on the floor.
        ys, xs = gold.nonzero()
        row = int(frame.shape[0] * 0.62) + int(ys.min())
        cx = int(xs.mean())
        plate = frame[row - 16: row - 4, max(0, cx - 30): cx + 30]
        self.assertGreater(int(plate.size), 0)
        # The plate must stay dark enough that gold type remains readable,
        # even when a character stands behind it.
        self.assertLess(float(plate.mean()), 120)
        gold_px = band[gold]
        self.assertGreater(float(gold_px.mean()) - float(plate.mean()), 40)

    def test_the_pour_changes_the_plate(self):
        from pipeline.talk3d import render_frame

        objs = ["yellow and blue paint", "mixing plate", "paper"]
        blue = render_frame(0.5, "gobika", "rest", [], "", False, act=2, act_t=0.9, episode_id="science_mix_colours", objects=objs)
        green = render_frame(0.5, "leela", "rest", [], "", False, act=4, act_t=1.0, episode_id="science_mix_colours", objects=objs)
        top_b = blue[700:1400]
        top_g = green[700:1400]
        blue_px = ((top_b[:, :, 2] > 160) & (top_b[:, :, 0] < 90)).sum()
        green_px = ((top_g[:, :, 1] > 120) & (top_g[:, :, 0] < 90) & (top_g[:, :, 2] < 120)).sum()
        self.assertGreater(int(blue_px), 400)
        self.assertGreater(int(green_px), 400)

    def test_a_real_choice_keeps_its_answer(self):
        import json
        from pipeline.lessonscript import precise_lines
        from pipeline.render import duration_ok

        ep = json.loads((ROOT / "data" / "episodes_retired" / "rocket_lab_01.json").read_text(encoding="utf-8"))
        text = " ".join(line["text"] for line in precise_lines(ep))
        self.assertIn("Push its own gas", text)
        self.assertNotIn("yes, or no", text.lower())
        self.assertTrue(duration_ok("short", 55))
        self.assertFalse(duration_ok("short", 70))

    def test_a_question_hook_is_kept(self):
        import json
        from pipeline.lessonscript import precise_lines

        ep = json.loads((ROOT / "data" / "episodes_retired" / "rocket_lab_01.json").read_text(encoding="utf-8"))
        self.assertIn("rocket", precise_lines(ep)[0]["text"].lower())

    def test_the_rocket_picture_matches_the_words(self):
        import json
        import numpy as np
        from pipeline.bench import draw_rocket
        from pipeline.lessonscript import precise_lines

        ep = json.loads((ROOT / "data" / "episodes_retired" / "rocket_lab_01.json").read_text(encoding="utf-8"))
        lines = precise_lines(ep)
        text = " ".join(line["text"] for line in lines)
        self.assertIn("Air goes out", text)
        self.assertIn("the other way", text)
        self.assertNotIn("pick up the balloon", text)
        balloon_line = next(line for line in lines if "Air goes out" in line["text"])
        self.assertEqual(balloon_line["act"], balloon_line["scene"])
        still = np.asarray(draw_rocket(1, 0.2, (640, 480)))
        flying = np.asarray(draw_rocket(5, 1.0, (640, 480)))
        red = lambda im: np.where((im[:, :, 0] > 160) & (im[:, :, 1] < 90) & (im[:, :, 2] < 90))
        still_x = red(still[:, :, :])[1].mean()
        flying_x = red(flying[:, :, :])[1].mean()
        self.assertGreater(float(flying_x), float(still_x) + 80)
        gas = np.asarray(draw_rocket(6, 1.0, (640, 480)))
        gold = np.where((gas[:, :, 0] > 220) & (gas[:, :, 1] > 150) & (gas[:, :, 2] < 90))
        self.assertGreater(int(gold[0].mean()), 200)

    def test_title_drops_shorts_tag_and_brackets(self):
        from pipeline.upload import clean_title, write_lesson_thumb

        self.assertEqual(clean_title("Mix Colours #shorts | GoGo <b>"), "Mix Colours | GoGo b")
        photo = ROOT / "assets" / "lessons" / "science_mix_colours.jpg"
        dest = Path("/tmp/gogo-thumb-test.jpg")
        write_lesson_thumb(photo, "Mix Colours: Yellow and Blue", dest)
        from PIL import Image
        with Image.open(dest) as im:
            self.assertEqual(im.size, (1280, 720))

    def test_daily_captions_read_talk3d_and_stage_cue_files(self):
        from pipeline.daily3d import spoken_cues

        wrapped = {"cues": [{"start": 0.1, "end": 1.2, "text": "Hello."}], "mouth": [{"shape": "ah"}]}
        self.assertEqual(spoken_cues(wrapped), [(0.1, 1.2, "Hello.")])
        listed = [{"start": 0.0, "end": 0.5, "text": "Yes!"}]
        self.assertEqual(spoken_cues(listed), [(0.0, 0.5, "Yes!")])
        self.assertEqual(spoken_cues({"mouth": []}), [])
        self.assertEqual(spoken_cues(["nope", {"text": "x"}]), [])

    def test_every_lesson_line_fits_on_a_caption(self):
        import json
        from pipeline.lessonscript import precise_lines

        too_long = []
        for path in sorted((ROOT / "data" / "episodes").glob("*.json")):
            ep = json.loads(path.read_text(encoding="utf-8"))
            for line in precise_lines(ep):
                if len(line["text"].split()) > 22:
                    too_long.append(f"{ep['id']}: {line['text']}")
        self.assertEqual(too_long, [])


    def test_wide_frame_shows_the_classroom_not_just_the_floor(self):
        from pipeline.talk3d import render_frame

        frame = render_frame(0.5, "leela", "rest", [], "", True)
        # The full room is extended to 16:9, so the board sits in the upper half,
        # not only in the top 360px. A floor-only crop has almost none of it.
        upper = frame[:540]
        board = (
            (upper[:, :, 1] > upper[:, :, 0] + 15)
            & (upper[:, :, 1] > upper[:, :, 2] + 10)
            & (upper[:, :, 1] > 55)
            & (upper[:, :, 1] < 160)
        )
        self.assertGreater(int(board.sum()), 4000)
        # The top of the frame is ceiling or wall, not floorboards.
        top = frame[:80]
        wood = (top[:, :, 0] > 140) & (top[:, :, 1] > 100) & (top[:, :, 1] < 160) & (top[:, :, 2] < 90)
        self.assertLess(int(wood.sum()), 5000)

    def test_wide_cast_fills_the_frame_and_stands_on_the_floor(self):
        import numpy as np
        from pipeline.talk3d import _cast_layout, _sprite

        height = 1080
        slots, feet = _cast_layout("leela", True, height)
        speaker_vis = None
        for name, (cx, body) in slots.items():
            sprite = _sprite(name, "rest", int(body))
            ys = np.where(sprite[:, :, 3] > 16)[0]
            visible = int(ys.max() - ys.min() + 1)
            frac = visible / height
            if name == "leela":
                self.assertGreaterEqual(frac, 0.65)
                self.assertLessEqual(frac, 0.75)
                self.assertGreaterEqual(feet[name], int(height * 0.93))
                speaker_vis = frac
            else:
                self.assertGreaterEqual(frac, 0.50)
                self.assertLessEqual(frac, 0.60)
                self.assertGreaterEqual(feet[name], int(height * 0.90))
        self.assertIsNotNone(speaker_vis)

    def test_short_cast_stands_on_the_floor(self):
        import numpy as np
        from pipeline.talk3d import _cast_layout, _sprite, _visible_sole

        height = 1920
        width = 1080
        # The wall/floor line in the Short crop is around 0.66 of the frame.
        floor_line = int(height * 0.70)
        for speaker in ("leela", "gobika", "gokul"):
            slots, feet = _cast_layout(speaker, False, height)
            for name, (cx, body) in slots.items():
                self.assertGreaterEqual(feet[name], int(height * 0.90), name)
                sprite = _sprite(name, "rest", int(body))
                ys = np.where(sprite[:, :, 3] > 16)[0]
                xs = np.where(sprite[:, :, 3] > 16)[1]
                visible = int(ys.max() - ys.min() + 1)
                frac = visible / height
                y = feet[name] - _visible_sole(sprite)
                vis_top = y + int(ys.min())
                vis_bot = y + int(ys.max())
                vis_left = int(width * cx - sprite.shape[1] / 2) + int(xs.min())
                vis_right = int(width * cx - sprite.shape[1] / 2) + int(xs.max())
                self.assertGreaterEqual(vis_top, 0, name)
                self.assertLess(vis_bot, height, name)
                self.assertGreaterEqual(vis_bot, floor_line, name)
                self.assertGreaterEqual(vis_left, 0, name)
                self.assertLess(vis_right, width, name)
                if name == speaker:
                    self.assertGreaterEqual(frac, 0.65)
                    self.assertLessEqual(frac, 0.80)
                else:
                    self.assertGreaterEqual(frac, 0.42)
                    self.assertLessEqual(frac, 0.58)
                    # Heads stay below the Short topic card (bottom ~28% of the frame).
                    self.assertGreater(vis_top, int(height * 0.30), name)

    def test_breath_does_not_lift_feet_off_the_floor(self):
        from pipeline.talk3d import _pose
        dx, dy, scale = _pose(0.8, "gobika", "gobika")
        self.assertEqual(dy, 0)
        self.assertNotEqual(scale, 1.0)

    def test_contact_shadow_is_soft_not_a_black_oval(self):
        import numpy as np
        from pipeline.talk3d import _shadow

        canvas = np.full((200, 400, 3), 200, dtype=np.uint8)
        _shadow(canvas, 200, 100, 50)
        dark = canvas.mean(axis=2)
        # The umbra is darker than the floor, but a blur means many mid-grey pixels.
        self.assertLess(float(dark.min()), 160)
        mid = ((dark > 80) & (dark < 170)).sum()
        solid = (dark < 40).sum()
        self.assertGreater(int(mid), 200)
        self.assertLess(int(solid), 80)

    def test_teen_episodes_use_the_classroom_renderer(self):

        import json
        from pipeline.talk3d import render_frame, write_storyboard

        ep = json.loads((ROOT / "data" / "episodes" / "t_sun_scale.json").read_text(encoding="utf-8"))
        self.assertEqual(ep.get("band"), "teen")
        a = render_frame(0.4, "leela", "rest", [], ep["title_on_screen"], False, episode_id=ep["id"])
        b = render_frame(1.8, "gokul", "Ah", [], ep["title_on_screen"], False, open_amount=0.5, episode_id=ep["id"])
        self.assertEqual(a.shape[1], 1080)
        self.assertEqual(a.shape[0], 1920)
        # Two times are not the same picture: the room drifts and the cast shifts.
        self.assertGreater(float(abs(a.astype("int16") - b.astype("int16")).mean()), 2.0)
        dest = Path("/tmp/gogo-teen-classroom-storyboard.jpg")
        write_storyboard(ep, dest)
        self.assertTrue(dest.is_file() and dest.stat().st_size > 1000)

    def test_teen_long_script_skips_short_line_limits(self):
        import json
        from pipeline.scriptcheck import ScriptError, validate_episode, validate_script
        from pipeline.render import duration_ok

        script = json.loads((ROOT / "data" / "scripts" / "t_long_orbits.json").read_text(encoding="utf-8"))
        validate_episode(script)
        validate_script(script, short=False)
        with self.assertRaises(ScriptError):
            validate_script(script, short=True)
        validate_script({"id": "t_long_orbits", "lines": script["short_lines"]}, short=True)
        self.assertTrue(duration_ok("long", 7 * 60, "teen"))
        self.assertFalse(duration_ok("long", 20 * 60, "teen"))



if __name__ == "__main__":
    unittest.main()
