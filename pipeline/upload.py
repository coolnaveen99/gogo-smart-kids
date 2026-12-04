"""Upload a Made-for-Kids video and attach English captions.

Resumable uploads retry transient HTTP 500/502/503/504 and dropped
connections in-process, which is the YouTube Data API resumable protocol.
A 1-unit playlist listing skips a second upload when this exact title was
already accepted in the last 36 hours (a run that died after YouTube said
yes, before posted.csv was written).
"""
from __future__ import annotations

import os
import random
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

from pipeline.config import (
    CATEGORY_EDUCATION, CHANNEL_ID, CHANNEL_TITLE, DEFAULT_AUDIO,
    DEFAULT_LANG, DESCRIPTION_FOOTER, FONT_BOLD, publish_privacy,
)
from pipeline.qc import MediaQcError, write_qc_report

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]
RETRIABLE = {500, 502, 503, 504}
MAX_RETRIES = 8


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
    items = youtube.channels().list(part="id,snippet,contentDetails", mine=True).execute().get("items") or []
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


def _norm_title(title: str) -> str:
    return " ".join((title or "").lower().split())


def _parse_rfc3339(value: str) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def find_recent_same_title(youtube, title: str, channel: dict | None = None, hours: float = 36) -> str | None:
    """Return a video id if this exact title was uploaded recently. Soft-fails closed."""
    try:
        uploads = (
            ((channel or {}).get("contentDetails") or {}).get("relatedPlaylists") or {}
        ).get("uploads")
        if not uploads:
            return None
        resp = youtube.playlistItems().list(
            part="snippet", playlistId=uploads, maxResults=25,
        ).execute()
        want = _norm_title(title)[:100]
        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
        for item in resp.get("items") or []:
            sn = item.get("snippet") or {}
            published = _parse_rfc3339(sn.get("publishedAt") or "")
            if published is not None and published < cutoff:
                continue
            if _norm_title(sn.get("title") or "")[:100] == want:
                vid = ((sn.get("resourceId") or {}).get("videoId")) or ""
                if vid:
                    return vid
    except Exception as exc:  # noqa: BLE001
        print(f"WARNING: duplicate check skipped: {type(exc).__name__}")
    return None


def resumable_insert(request):
    """Finish a resumable videos.insert, retrying only transient failures."""
    response = None
    retries = 0
    while response is None:
        try:
            status, response = request.next_chunk()
            if status:
                print(f"  upload {int(status.progress() * 100)}%", flush=True)
            retries = 0
        except HttpError as exc:
            code = getattr(getattr(exc, "resp", None), "status", None)
            if code in RETRIABLE and retries < MAX_RETRIES:
                retries += 1
                delay = min(2 ** retries, 60) + random.random()
                print(f"Transient upload HTTP {code}; retry {retries}/{MAX_RETRIES} in {delay:.1f}s", flush=True)
                time.sleep(delay)
                continue
            raise
        except (OSError, ConnectionError, TimeoutError) as exc:
            if retries < MAX_RETRIES:
                retries += 1
                delay = min(2 ** retries, 60) + random.random()
                print(f"Transient network error ({exc}); retry {retries}/{MAX_RETRIES} in {delay:.1f}s", flush=True)
                time.sleep(delay)
                continue
            raise
    if not isinstance(response, dict) or "id" not in response:
        raise RuntimeError(f"Upload failed with an unexpected response: {response}")
    return response


def clean_text(value: str, limit: int) -> str:
    """YouTube rejects angle brackets and control characters with invalidVideoMetadata."""
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", value or "")
    text = text.replace("<", "").replace(">", "")
    text = re.sub(r"[ \t]+", " ", text).strip()
    return text[:limit]


def clean_title(value: str) -> str:
    """#shorts in the title is ignored by search and is rare on Shorts that travel."""
    text = re.sub(r"\s*#shorts\b", "", clean_text(value, 140), flags=re.I)
    text = re.sub(r"\s{2,}", " ", text).strip(" |-")
    return text[:100]


def write_lesson_thumb(photo: Path, title: str, dest: Path) -> Path:
    """1280x720 frame. Shorts custom thumbnails have been allowed since 3 Nov 2026."""
    from PIL import Image, ImageDraw, ImageFont

    src = Image.open(photo).convert("RGB")
    scale = max(1280 / src.width, 720 / src.height)
    resized = src.resize((max(1280, int(src.width * scale)), max(720, int(src.height * scale))), Image.Resampling.LANCZOS)
    left = max(0, (resized.width - 1280) // 2)
    top = max(0, (resized.height - 720) // 2)
    canvas = resized.crop((left, top, left + 1280, top + 720))
    draw = ImageDraw.Draw(canvas)
    label = clean_title(title)[:42] or "GoGo Smart Kids"
    font = ImageFont.truetype(str(FONT_BOLD), 48)
    draw.rectangle((0, 620, 1280, 720), fill=(20, 24, 28))
    draw.text((36, 642), label, font=font, fill=(255, 255, 255))
    dest.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(dest, "JPEG", quality=86)
    return dest


def _video_ready(youtube, video_id: str) -> bool:
    try:
        items = youtube.videos().list(part="processingDetails", id=video_id).execute().get("items") or []
    except HttpError:
        return False
    if not items:
        return False
    state = (items[0].get("processingDetails") or {}).get("processingStatus") or ""
    return state in {"succeeded", "terminated"}


def _wait_ready(youtube, video_id: str) -> None:
    """Shorts thumbnails and captions fail while YouTube is still processing the file."""
    for attempt in range(5):
        if _video_ready(youtube, video_id):
            return
        if attempt < 4:
            time.sleep(8)


def _set_thumbnail(youtube, video_id: str, path: Path | None) -> None:
    if path is None or not path.is_file():
        return
    try:
        youtube.thumbnails().set(
            videoId=video_id,
            media_body=MediaFileUpload(str(path), mimetype="image/jpeg"),
        ).execute()
        print(f"Custom thumbnail set ({path.name})")
    except Exception as exc:  # noqa: BLE001
        print(f"WARNING: thumbnail not set: {type(exc).__name__}")


def _attach_captions(youtube, video_id: str, srt: Path) -> None:
    youtube.captions().insert(
        part="snippet",
        body={"snippet": {"videoId": video_id, "language": "en", "name": "English", "isDraft": False}},
        media_body=MediaFileUpload(str(srt), mimetype="application/x-subrip"),
    ).execute()
    print(f"Attached English captions from {srt.name}")


def upload_video(
    path: Path,
    title: str,
    description: str,
    tags: list[str],
    is_short: bool = False,
    srt: Path | None = None,
    privacy: str | None = None,
    thumbnail: Path | None = None,
) -> tuple[str, str]:
    """Upload one file. Returns the video id and the privacy YouTube confirmed."""
    try:
        report = write_qc_report(path, srt, short=is_short)
    except MediaQcError as exc:
        raise SystemExit(f"Refusing to upload: {exc}") from exc
    chosen = publish_privacy(privacy)
    youtube = client()
    channel = assert_gogo_channel(youtube)
    title = clean_title(title)
    description = clean_text(description + DESCRIPTION_FOOTER, 4900)
    tags = [clean_text(tag, 30) for tag in tags if clean_text(tag, 30)][:20]
    dup = find_recent_same_title(youtube, title, channel)
    if dup:
        print(f"Already uploaded as https://youtu.be/{dup}; not sending the file again")
        if srt and srt.exists():
            try:
                _attach_captions(youtube, dup, srt)
            except Exception as exc:  # noqa: BLE001
                print(f"WARNING: captions not reattached: {type(exc).__name__}")
        return dup, chosen
    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags,
            "categoryId": CATEGORY_EDUCATION,
            "defaultLanguage": DEFAULT_LANG,
            "defaultAudioLanguage": DEFAULT_AUDIO,
        },
        "status": {
            "privacyStatus": chosen,
            "selfDeclaredMadeForKids": True,
            # Fictional stylized characters. Not a real child, so this stays false.
            "containsSyntheticMedia": False,
            "embeddable": True,
        },
    }
    media = MediaFileUpload(str(path), chunksize=8 * 1024 * 1024, resumable=True, mimetype="video/mp4")
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = resumable_insert(request)
    video_id = response["id"]
    confirmed = (response.get("status") or {}).get("privacyStatus") or chosen
    print(f"Uploaded {path.name} -> https://youtu.be/{video_id} ({confirmed}, madeForKids)")
    if (srt and srt.exists()) or (thumbnail is not None and thumbnail.is_file()):
        _wait_ready(youtube, video_id)
    if srt and srt.exists():
        try:
            _attach_captions(youtube, video_id, srt)
        except HttpError as exc:
            code = getattr(getattr(exc, "resp", None), "status", None)
            if code in RETRIABLE:
                time.sleep(2)
                _attach_captions(youtube, video_id, srt)
            else:
                print(f"WARNING: captions failed: HTTP {code}")
    _set_thumbnail(youtube, video_id, thumbnail)
    return video_id, confirmed


def auto_publish_enabled() -> bool:
    """Naveen asked for fully automatic posting. GOGO_AUTO_PUBLISH=0 turns it off."""
    return os.environ.get("GOGO_AUTO_PUBLISH", "1").strip().lower() not in ("0", "false", "no")


def auto_publish(video_id: str, qc_path: Path) -> str:
    """Make an upload public only when its saved quality report passed. Returns the privacy now set."""
    import json as _json

    try:
        report = _json.loads(Path(qc_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        print(f"Auto-publish skipped: no readable quality report at {qc_path}")
        return "private"
    if not report.get("ok"):
        print(f"Auto-publish skipped: quality report failed ({report.get('error')})")
        return "private"
    if not auto_publish_enabled():
        print("Auto-publish is off (GOGO_AUTO_PUBLISH=0); left private")
        return "private"
    youtube = client()
    assert_gogo_channel(youtube)
    youtube.videos().update(
        part="status",
        body={"id": video_id, "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": True, "embeddable": True}},
    ).execute()
    print(f"Quality report passed; https://youtu.be/{video_id} is now public")
    return "public"


def add_to_playlists(video_id: str, names: list[str]) -> None:
    import json as _json
    from pipeline.config import DATA

    stored = _json.loads((DATA / "playlists.json").read_text(encoding="utf-8"))
    youtube = client()
    for name in names:
        pid = stored.get(name)
        if not pid:
            print(f"playlist not found: {name}")
            continue
        try:
            youtube.playlistItems().insert(
                part="snippet",
                body={"snippet": {"playlistId": pid, "resourceId": {"kind": "youtube#video", "videoId": video_id}}},
            ).execute()
            print(f"added to {name}")
        except HttpError as exc:
            print(f"playlist add failed {name}: HTTP {getattr(getattr(exc, 'resp', None), 'status', None)}")
