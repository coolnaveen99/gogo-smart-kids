"""Set one existing video's privacy. Public still needs YOUTUBE_PUBLISH_APPROVED=1."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.config import publish_privacy  # noqa: E402
from pipeline.upload import assert_gogo_channel, client  # noqa: E402


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("usage: set_privacy.py VIDEO_ID private|unlisted|public")
    video_id, requested = sys.argv[1], publish_privacy(sys.argv[2])
    youtube = client()
    channel = assert_gogo_channel(youtube)
    listed = youtube.videos().list(part="snippet,status", id=video_id).execute().get("items") or []
    if not listed:
        raise SystemExit(f"{video_id} was not found on {channel.get('snippet', {}).get('title')}")
    item = listed[0]
    snippet = item["snippet"]
    status = item.get("status") or {}
    title = snippet.get("title") or ""
    if title.startswith("TEST"):
        title = "Mix Colours: Yellow and Blue #shorts | GoGo Smart Kids | Ages 2-10"
    body = {
        "id": video_id,
        "snippet": {
            "title": title[:100],
            "description": snippet.get("description") or "",
            "categoryId": snippet.get("categoryId") or "27",
            "tags": snippet.get("tags") or [],
        },
        "status": {
            "privacyStatus": requested,
            "selfDeclaredMadeForKids": True,
            "embeddable": True,
        },
    }
    updated = youtube.videos().update(part="snippet,status", body=body).execute()
    privacy = (updated.get("status") or {}).get("privacyStatus") or status.get("privacyStatus")
    print(f"NOW {privacy} https://youtube.com/shorts/{video_id}")
    print(updated.get("snippet", {}).get("title"))


if __name__ == "__main__":
    main()
