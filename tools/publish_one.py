"""Render one landscape lesson and upload it public on GoGo Smart Kids.

This is a real lesson, not a test title. It is recorded in posted.csv so the
daily job will not upload the same episode again.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.daily3d import append_posted  # noqa: E402
from pipeline.lessonscript import lesson_photo  # noqa: E402
from pipeline.state import begin, fail, finish  # noqa: E402
from pipeline.talk3d import assemble_talk  # noqa: E402
from pipeline.tts import write_srt  # noqa: E402
from pipeline.upload import upload_video, write_lesson_thumb  # noqa: E402

EPISODE = "rocket_lab_01"


def main() -> None:
    ep = json.loads((ROOT / "data" / "episodes" / f"{EPISODE}.json").read_text(encoding="utf-8"))
    work = Path("/tmp/gogo-full-upload")
    video = work / "lesson.mp4"
    begin(EPISODE, "match")
    try:
        cues = assemble_talk(ep, video, work, speak=True, wide=True)
        srt = write_srt(cues, work / "lesson.srt")
        photo = lesson_photo(EPISODE)
        title_on = ep.get("title_on_screen") or "How Does a Rocket Fly?"
        thumb = write_lesson_thumb(photo, title_on, work / "thumb.jpg") if photo else None
        title = "How Does a Rocket Fly? Rocket Science for Kids | GoGo Smart Kids | Ages 2-10"
        description = (ep.get("description") or title_on) + "\n\n" + (ep.get("safety") or "")
        video_id, privacy = upload_video(
            video,
            title,
            description,
            ["GoGo Smart Kids", "Ages 2-10", "rocket", "science for kids"],
            is_short=False,
            srt=srt,
            privacy="public",
            thumbnail=thumb,
        )
    except SystemExit:
        fail(EPISODE, "match", "upload refused")
        raise
    finish(EPISODE, "match", video_id, privacy, str(video), url=f"https://youtu.be/{video_id}")
    append_posted(EPISODE, video_id, video, privacy, kind="match")
    print(f"PUBLIC https://youtu.be/{video_id} ({privacy})")


if __name__ == "__main__":
    main()
