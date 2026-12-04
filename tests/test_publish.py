"""Privacy, captions, script rules, and the upload lock."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class PublishTests(unittest.TestCase):
    def tearDown(self) -> None:
        os.environ.pop("YOUTUBE_PRIVACY_STATUS", None)
        os.environ.pop("YOUTUBE_PUBLISH_APPROVED", None)
        os.environ.pop("GOGO_JOBS_PATH", None)

    def test_public_needs_a_person_to_approve_it(self) -> None:
        from pipeline.config import publish_privacy

        self.assertEqual(publish_privacy(None), "private")
        self.assertEqual(publish_privacy("unlisted"), "unlisted")
        with self.assertRaises(SystemExit):
            publish_privacy("public")
        os.environ["YOUTUBE_PUBLISH_APPROVED"] = "1"
        self.assertEqual(publish_privacy("public"), "public")

    def test_a_bad_caption_file_is_refused(self) -> None:
        from pipeline.qc import MediaQcError, assert_captions_ok

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.srt"
            path.write_text("1\n00:00:02,000 --> 00:00:01,000\nHello\n", encoding="utf-8")
            with self.assertRaises(MediaQcError):
                assert_captions_ok(path)

    def test_a_pour_without_a_grown_up_is_refused(self) -> None:
        from pipeline.scriptcheck import ScriptError, validate_script

        with self.assertRaises(ScriptError):
            validate_script({"id": "x", "lines": [{"who": "gobika", "text": "I pour the blue."}]}, short=True)

    def test_the_same_episode_cannot_be_uploaded_twice(self) -> None:
        from pipeline.state import begin, finish

        with tempfile.TemporaryDirectory() as tmp:
            os.environ["GOGO_JOBS_PATH"] = str(Path(tmp) / "jobs.json")
            begin("colours", "short")
            with self.assertRaises(SystemExit):
                begin("colours", "short")
            finish("colours", "short", "abc", "private")
            with self.assertRaises(SystemExit):
                begin("colours", "short")

    def test_a_missing_title_is_refused(self) -> None:
        from pipeline.scriptcheck import ScriptError, validate_episode

        with self.assertRaises(ScriptError):
            validate_episode({"id": "colours", "lines": [{"who": "leela", "text": "Hi."}]})

    def test_a_tiny_file_writes_a_failed_report(self) -> None:
        from pipeline.qc import MediaQcError, write_qc_report

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tiny.mp4"
            path.write_bytes(b"not a video")
            with self.assertRaises(MediaQcError):
                write_qc_report(path, short=True)
            report = json.loads(path.with_suffix(".qc.json").read_text(encoding="utf-8"))
            self.assertFalse(report["ok"])
            self.assertIn("bytes", report["error"])

    def test_a_zip_path_that_escapes_is_refused(self) -> None:
        import io
        import zipfile
        from pipeline.talk3d import _safe_members

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("../escape.txt", "no")
        buf.seek(0)
        with zipfile.ZipFile(buf) as zf:
            with self.assertRaises(RuntimeError):
                _safe_members(zf)


    def test_auto_publish_stays_private_without_a_passing_report(self) -> None:
        from pipeline.upload import auto_publish

        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "none.qc.json"
            self.assertEqual(auto_publish("abc12345678", missing), "private")
            failed = Path(tmp) / "bad.qc.json"
            failed.write_text(json.dumps({"ok": False, "error": "loud"}), encoding="utf-8")
            self.assertEqual(auto_publish("abc12345678", failed), "private")

    def test_storyboard_shows_each_step(self) -> None:
        import json as js
        from pipeline.talk3d import write_storyboard

        ep = js.loads((ROOT / "data" / "episodes_retired" / "science_mix_colours.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "storyboard.jpg"
            write_storyboard(ep, dest)
            self.assertGreater(dest.stat().st_size, 10_000)


if __name__ == "__main__":
    unittest.main()
