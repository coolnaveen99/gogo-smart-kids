"""Pick the next episode, render a long video + Short, optionally upload privately."""
from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pipeline.config import CHANNEL_ID, DATA, OUT, ROOT, SCRIPTS
from pipeline.scriptcheck import ScriptError, validate_episode, validate_script
from pipeline.state import begin, fail, finish
from pipeline.render import duration_ok, render_long, render_short
from pipeline import upload as up

IST = timezone(timedelta(hours=5, minutes=30))
POSTED = DATA / "posted.csv"
EPISODES = DATA / "episodes.json"


def load_episodes() -> list[dict]:
    return json.loads(EPISODES.read_text(encoding="utf-8"))


def load_script(eid: str) -> dict:
    path = SCRIPTS / f"{eid}.json"
    if not path.exists():
        raise SystemExit(f"No pre-written script for {eid} at {path}. Add one, or wait for later episodes.")
    return json.loads(path.read_text(encoding="utf-8"))


def posted_ids() -> set[str]:
    if not POSTED.exists():
        return set()
    rows = list(csv.DictReader(POSTED.read_text(encoding="utf-8").splitlines()))
    return {r["episode"] for r in rows if r.get("kind") == "long"}


def next_episode(wanted: str | None) -> dict:
    eps = load_episodes()
    if wanted:
        for ep in eps:
            if ep["id"] == wanted:
                return ep
        raise SystemExit(f"Unknown episode id {wanted}")
    done = posted_ids()
    for ep in eps:
        if ep["id"] not in done and (SCRIPTS / f"{ep['id']}.json").exists():
            return ep
    raise SystemExit("No unposted episode with a script is left.")


def record(episode: str, kind: str, video_id: str, privacy: str, path: str) -> None:
    new = not POSTED.exists()
    with POSTED.open("a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["date", "episode", "kind", "video_id", "privacy", "path"])
        if new:
            w.writeheader()
        w.writerow({
            "date": datetime.now(IST).strftime("%Y-%m-%d %H:%M IST"),
            "episode": episode, "kind": kind, "video_id": video_id,
            "privacy": privacy, "path": path,
        })


def word_count(script: dict) -> int:
    return sum(len((l.get("text") or "").split()) for l in script.get("lines") or [])


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--episode", help="Episode id such as ep01")
    p.add_argument("--skip-upload", action="store_true")
    p.add_argument("--upload", action="store_true", help="Upload if secrets exist (still private)")
    p.add_argument("--short-only", action="store_true")
    p.add_argument("--long-only", action="store_true")
    args = p.parse_args(argv)

    ep = next_episode(args.episode)
    script = load_script(ep["id"])
    try:
        validate_episode(script)
        validate_script(script)
    except ScriptError as exc:
        raise SystemExit(f"Refusing to render: {exc}") from exc
    # merge script title/safety onto episode metadata
    for k in ("title", "youtube_title", "description", "safety", "teaser", "board", "short_title", "band", "theme", "playlists", "tags", "title_on_screen"):
        if script.get(k):
            ep[k] = script[k]
    print(f"Episode {ep['id']}: {ep['title']} ({word_count(script)} words)")

    work = OUT / "work" / ep["id"]
    work.mkdir(parents=True, exist_ok=True)
    long_path = srt = None
    short_path = None
    long_dur = short_dur = 0.0

    if not args.short_only:
        long_path, srt, long_dur = render_long(ep, script, work)
        print(f"Long video {long_path} {long_dur:.1f}s  ok={duration_ok('long', long_dur, ep.get('band') or 'big')}")
    if not args.long_only:
        short_path, short_dur = render_short(ep, script, work)
        print(f"Short {short_path} {short_dur:.1f}s  ok={duration_ok('short', short_dur, ep.get('band') or 'big')}")

    do_upload = args.upload and not args.skip_upload
    if do_upload and not up.has_secrets():
        print("Skipping upload: YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN are not set.")
        do_upload = False
    if do_upload:
        tags = ep.get("tags") or ["GoGo Smart Kids", "for kids", "ages 2-10", "preschool", "kids learning", ep.get("band") or "kids", ep.get("subject") or "learning", "Ms. Leela", "Gobika", "Gokul Raam"]
        from pipeline.lessonscript import lesson_photo
        from pipeline.upload import write_lesson_thumb
        thumb = None
        photo = lesson_photo(ep["id"])
        if photo is not None:
            try:
                thumb = write_lesson_thumb(photo, ep.get("short_title") or ep.get("title") or ep["id"], work / "thumb.jpg")
            except OSError:
                thumb = None
        if long_path:
            begin(ep["id"], "long")
            try:
                vid, privacy = up.upload_video(
                    long_path,
                    (ep.get("youtube_title") or ep["title"])[:100],
                    ep.get("description") or ep["title"],
                    tags,
                    srt=srt,
                    thumbnail=thumb,
                )
            except SystemExit:
                fail(ep["id"], "long", "upload refused")
                raise
            privacy = up.auto_publish(vid, long_path.with_suffix(".qc.json"))
            up.add_to_playlists(vid, ep.get("playlists") or ["All Episodes | GoGo Smart Kids"])
            finish(ep["id"], "long", vid, privacy, str(long_path.relative_to(ROOT)), url=f"https://youtu.be/{vid}", channel_id=CHANNEL_ID, qc=str(long_path.with_suffix(".qc.json")))
            record(ep["id"], "long", vid, privacy, str(long_path.relative_to(ROOT)))
        if short_path:
            begin(ep["id"], "short")
            try:
                stitle = (ep.get("short_title") or ep["title"])[:100]
                vid, privacy = up.upload_video(short_path, stitle, ep.get("description") or ep["title"], tags, is_short=True, thumbnail=thumb)
            except SystemExit:
                fail(ep["id"], "short", "upload refused")
                raise
            privacy = up.auto_publish(vid, short_path.with_suffix(".qc.json"))
            finish(ep["id"], "short", vid, privacy, str(short_path.relative_to(ROOT)), url=f"https://youtu.be/{vid}", channel_id=CHANNEL_ID, qc=str(short_path.with_suffix(".qc.json")))
            record(ep["id"], "short", vid, privacy, str(short_path.relative_to(ROOT)))
    else:
        print("Render only. No upload.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
