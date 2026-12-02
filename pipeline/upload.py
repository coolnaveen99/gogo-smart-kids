"""Upload a private Made-for-Kids video and attach English captions."""
from __future__ import annotations

import os
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from pipeline.config import (
    CATEGORY_EDUCATION, CHANNEL_ID, CHANNEL_TITLE, DEFAULT_AUDIO,
    DEFAULT_LANG, DESCRIPTION_FOOTER, PRIVACY_STATUS,
)

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]


def has_secrets() -> bool:
    return all(os.environ.get(k) for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))


def credentials() -> Credentials:
    missing = [k for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN") if not os.environ.get(k)]
    if missing:
        raise SystemExit("Missing YouTube secrets: " + ", ".join(missing) + ". See docs/youtube-oauth.md")
    creds = Credentials(
        token=None,
        refresh_token=os.environ["YT_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"],
        scopes=SCOPES,
    )
    creds.refresh(Request())
    return creds


def client():
    return build("youtube", "v3", credentials=credentials(), cache_discovery=False)


def assert_gogo_channel(youtube=None) -> dict:
    youtube = youtube or client()
    items = youtube.channels().list(part="id,snippet", mine=True).execute().get("items") or []
    if not items:
        raise SystemExit("OAuth token is not linked to any YouTube channel.")
    item = items[0]
    cid = item["id"]
    title = item["snippet"]["title"]
    print(f"Authorized channel: {title} ({cid})")
    if cid != CHANNEL_ID:
        raise SystemExit(
            f"This token is for {title} ({cid}), not {CHANNEL_TITLE} ({CHANNEL_ID}). "
            "Do not upload. Re-run tools/get_refresh_token.py and pick GoGo Smart Kids."
        )
    return item


def upload_video(path: Path, title: str, description: str, tags: list[str], is_short: bool = False, srt: Path | None = None) -> str:
    youtube = client()
    assert_gogo_channel(youtube)
    body = {
        "snippet": {
            "title": title[:100],
            "description": (description + DESCRIPTION_FOOTER)[:4900],
            "tags": tags[:20],
            "categoryId": CATEGORY_EDUCATION,
            "defaultLanguage": DEFAULT_LANG,
            "defaultAudioLanguage": DEFAULT_AUDIO,
        },
        "status": {
            "privacyStatus": PRIVACY_STATUS,
            "selfDeclaredMadeForKids": True,
        },
    }
    media = MediaFileUpload(str(path), chunksize=8 * 1024 * 1024, resumable=True, mimetype="video/mp4")
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        _, response = request.next_chunk()
    video_id = response["id"]
    privacy = (response.get("status") or {}).get("privacyStatus") or PRIVACY_STATUS
    print(f"Uploaded {path.name} -> https://youtu.be/{video_id} ({privacy}, madeForKids)")
    if srt and srt.exists():
        youtube.captions().insert(
            part="snippet",
            body={"snippet": {"videoId": video_id, "language": "en", "name": "English", "isDraft": False}},
            media_body=MediaFileUpload(str(srt), mimetype="application/x-subrip"),
        ).execute()
        print(f"Attached English captions from {srt.name}")
    return video_id
