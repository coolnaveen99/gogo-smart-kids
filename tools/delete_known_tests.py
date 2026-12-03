"""Delete the known unlisted review uploads. Refuses anything else.

One-shot helper. It will not delete a public video, a different channel,
or a title that does not look like a review test.
"""
from __future__ import annotations

import os
import sys
import time

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

CHANNEL_ID = "UCPuF9N6npxcGVcYZUfb4e4w"
VIDEO_IDS = ["Sd4PUvm6P64"]
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]


def main() -> int:
    missing = [k for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN") if not os.environ.get(k)]
    if missing:
        print("Missing " + ", ".join(missing))
        return 2
    creds = Credentials(
        token=None,
        refresh_token=os.environ["YT_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"],
        scopes=SCOPES,
    )
    creds.refresh(Request())
    youtube = build("youtube", "v3", credentials=creds, cache_discovery=False)
    mine = (youtube.channels().list(part="id,snippet", mine=True).execute().get("items") or [])
    if not mine or mine[0]["id"] != CHANNEL_ID:
        got = mine[0]["id"] if mine else "none"
        print(f"Wrong channel {got}")
        return 3
    print(f"Channel {mine[0]['snippet']['title']} ({CHANNEL_ID})")
    failed = 0
    for video_id in VIDEO_IDS:
        try:
            items = youtube.videos().list(part="snippet,status", id=video_id).execute().get("items") or []
        except HttpError as exc:
            print(f"LIST FAIL {video_id} HTTP {getattr(getattr(exc, 'resp', None), 'status', None)}")
            failed += 1
            continue
        if not items:
            print(f"ALREADY GONE {video_id}")
            continue
        title = (items[0].get("snippet") or {}).get("title") or ""
        privacy = (items[0].get("status") or {}).get("privacyStatus") or ""
        channel = (items[0].get("snippet") or {}).get("channelId") or ""
        print(f"FOUND {video_id} privacy={privacy} title={title!r}")
        allowed = (
            channel == CHANNEL_ID
            and privacy == "unlisted"
            and title.startswith("TEST ")
            and "delete me" in title.lower()
        )
        if not allowed:
            print(f"REFUSING {video_id}")
            failed += 1
            continue
        try:
            youtube.videos().delete(id=video_id).execute()
        except HttpError as exc:
            print(f"DELETE FAIL {video_id} HTTP {getattr(getattr(exc, 'resp', None), 'status', None)} {exc}")
            failed += 1
            continue
        gone = False
        for attempt in range(6):
            time.sleep(3)
            left = youtube.videos().list(part="id,status", id=video_id).execute().get("items") or []
            if not left:
                gone = True
                break
            privacy_now = (left[0].get("status") or {}).get("privacyStatus")
            print(f"still listed {video_id} try {attempt + 1} privacy={privacy_now}")
        if gone:
            print(f"DELETED {video_id}")
        else:
            print(f"STILL THERE {video_id}")
            failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
