"""Upload one unlisted GoGo Short so the owner can review it and delete it.

Does not write data/posted.csv, so the daily queue is unchanged.
"""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.stage3d import assemble_stage  # noqa: E402
from pipeline.upload import upload_video  # noqa: E402


def main() -> None:
    stamp = datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%d %b %H:%M")
    title = f"TEST delete me | GoGo Smart Kids | {stamp}"
    episode = {
        "id": "pipeline_test",
        "title": "Pipeline test",
        "lines": [
            {"who": "leela", "text": "Hello! This is a test video.", "scene": 1},
            {"who": "gobika", "text": "We are checking the stage and the reading.", "scene": 2},
            {"who": "gokul", "text": "You can delete this after you watch it.", "scene": 3},
        ],
    }
    work = Path("/tmp/gogo-sample-upload")
    video = work / "sample.mp4"
    assemble_stage(episode, video, work, speak=True)
    video_id = upload_video(
        video,
        title,
        "Pipeline test for GoGo Smart Kids. Not a lesson. Safe to delete after review.",
        ["GoGo Smart Kids"],
        is_short=True,
        privacy="unlisted",
    )
    print(f"REVIEW https://youtu.be/{video_id}")


if __name__ == "__main__":
    main()
