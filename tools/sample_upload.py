"""Render one lip-synced 3D Short and upload it unlisted.

This is a review file only. It is not written to posted.csv and it is not
added to a playlist, so the daily timer is unchanged.
"""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.talk3d import assemble_talk  # noqa: E402
from pipeline.tts import write_srt  # noqa: E402
from pipeline.upload import upload_video  # noqa: E402

LINES = [
    {"who": "leela", "text": "Hello! Watch my mouth."},
    {"who": "gobika", "text": "Can you hear my voice?"},
    {"who": "gokul", "text": "Delete this after you watch it."},
]


def main() -> None:
    stamp = datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%d %b %H:%M")
    work = Path("/tmp/gogo-sample-upload")
    video = work / "sample.mp4"
    cues = assemble_talk(
        {
            "id": "sample",
            "title": "Lip sync test",
            "title_on_screen": "Lip sync test",
            "lines": LINES,
        },
        video,
        work,
        speak=True,
    )
    srt = write_srt(cues, work / "sample.srt")
    spoken = " ".join(line["text"] for line in LINES)
    title = f"TEST lip sync delete me | GoGo Smart Kids | {stamp}"
    video_id = upload_video(
        video,
        title,
        "Test only, not a lesson. Unlisted so it can be deleted after review. " + spoken,
        ["GoGo Smart Kids"],
        is_short=True,
        srt=srt,
        privacy="unlisted",
    )
    print(f"REVIEW https://youtu.be/{video_id}")


if __name__ == "__main__":
    main()
