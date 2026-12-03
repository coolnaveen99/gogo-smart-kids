"""Render one real 3D lesson and upload it unlisted for review.

Not written to posted.csv and not added to a playlist, so the daily timer
and the next public lesson are unchanged. The title is marked TEST so it
does not match the real lesson title.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.lessonscript import lesson_photo  # noqa: E402
from pipeline.talk3d import assemble_talk  # noqa: E402
from pipeline.tts import write_srt  # noqa: E402
from pipeline.upload import upload_video, write_lesson_thumb  # noqa: E402

EPISODE = "science_mix_colours"


def main() -> None:
    stamp = datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%d %b %H:%M")
    ep = json.loads((ROOT / "data" / "episodes" / f"{EPISODE}.json").read_text(encoding="utf-8"))
    work = Path("/tmp/gogo-sample-upload")
    video = work / "sample.mp4"
    cues = assemble_talk(ep, video, work, speak=True)
    srt = write_srt(cues, work / "sample.srt")
    photo = lesson_photo(EPISODE)
    thumb = write_lesson_thumb(photo, ep.get("title_on_screen") or "Mix Colours", work / "thumb.jpg") if photo else None
    title = f"TEST review delete me | Mix Colours | GoGo | {stamp}"
    video_id, privacy = upload_video(
        video,
        title,
        "Unlisted review copy of the colour lesson. Delete after watching. Not the daily post.\n\n"
        + (ep.get("description") or "")
        + "\n\n"
        + (ep.get("safety") or ""),
        ["GoGo Smart Kids", "test"],
        is_short=True,
        srt=srt,
        privacy="unlisted",
        thumbnail=thumb,
    )
    print(f"REVIEW https://youtube.com/shorts/{video_id} ({privacy})")


if __name__ == "__main__":
    main()
