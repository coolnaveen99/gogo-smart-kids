"""Privacy, captions, script rules, and the upload lock."""
from __future__ import annotations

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


if __name__ == "__main__":
    unittest.main()
