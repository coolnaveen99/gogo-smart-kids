"""Render one vertical Short and upload it public on GoGo Smart Kids."""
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

EPISODE = "shapes_all_around_us"


def main() -> None:
    ep = json.loads((ROOT / "data" / "episodes" / f"{EPISODE}.json").read_text(encoding="utf-8"))
    work = Path("/tmp/gogo-full-upload")
    video = work / "lesson.mp4"
    begin(EPISODE, "shortnow")
    try:
        cues = assemble_talk(ep, video, work, speak=True, wide=False)
        srt = write_srt(cues, work / "lesson.srt")
        photo = lesson_photo(EPISODE)
        title_on = ep.get("title_on_screen") or "Shapes All Around Us"
        thumb = write_lesson_thumb(photo, title_on, work / "thumb.jpg") if photo else None
        title = "Shapes All Around Us | GoGo Smart Kids | Ages 2-10"
        description = (ep.get("description") or title_on) + "\n\n" + (ep.get("safety") or "") + "\n\n#shorts\n"
        video_id, privacy = upload_video(
            video,
            title,
            description,
            ["GoGo Smart Kids", "Ages 2-10", "shapes", "kids learning"],
            is_short=True,
            srt=srt,
            privacy="public",
            thumbnail=thumb,
        )
    except SystemExit:
        fail(EPISODE, "shortnow", "upload refused")
        raise
    finish(EPISODE, "shortnow", video_id, privacy, str(video), url=f"https://youtube.com/shorts/{video_id}")
    append_posted(EPISODE, video_id, video, privacy, kind="short")
    print(f"PUBLIC https://youtube.com/shorts/{video_id} ({privacy})")


if __name__ == "__main__":
    main()
