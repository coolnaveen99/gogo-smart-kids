"""Upload the 3D spoken test to GoGo Smart Kids. Unlisted. Not added to the daily queue."""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.upload import upload_video  # noqa: E402

VIDEO = Path(__file__).resolve().parent / "sample-3d.mp4"


def main() -> None:
    if not VIDEO.is_file():
        raise SystemExit(f"Missing {VIDEO}")
    stamp = datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%d %b %H:%M")
    title = f"TEST 3D voice delete me | GoGo Smart Kids | {stamp}"
    video_id = upload_video(
        VIDEO,
        title,
        "Test only, not a lesson. Spoken lines: Hello, this is a three-D test. "
        "Can you hear my voice? You can delete this after you watch it.",
        ["GoGo Smart Kids"],
        is_short=True,
        privacy="unlisted",
    )
    print(f"REVIEW https://youtu.be/{video_id}")


if __name__ == "__main__":
    main()
