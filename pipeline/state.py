"""Remember which episode and format already went to YouTube.

A flat posted.csv can be written twice by two jobs. This file is the lock.
UPLOADED is never claimed again. A crashed UPLOADING claim can be retried
after six hours.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from pipeline.config import DATA

STALE_S = 6 * 60 * 60


def _path() -> Path:
    return Path(os.environ.get("GOGO_JOBS_PATH") or (DATA / "jobs.json"))


def _load() -> dict:
    path = _path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"{path.name} is corrupt and was not overwritten.") from exc
    if not isinstance(data, dict):
        raise SystemExit(f"{path.name} must be a JSON object.")
    return data


def _save(data: dict) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def begin(episode: str, kind: str) -> None:
    key = f"{episode}:{kind}"
    data = _load()
    row = data.get(key) or {}
    status = row.get("status")
    age = time.time() - float(row.get("started") or 0)
    if status in ("UPLOADED", "PUBLISHED"):
        raise SystemExit(f"{key} is already {status} ({row.get('video_id')}). Not uploading again.")
    if status == "UPLOADING" and age < STALE_S:
        raise SystemExit(f"{key} is already being uploaded.")
    data[key] = {"status": "UPLOADING", "episode": episode, "kind": kind, "started": time.time()}
    _save(data)


def finish(
    episode: str,
    kind: str,
    video_id: str,
    privacy: str,
    path: str = "",
    *,
    url: str = "",
    channel_id: str = "",
    qc: str = "",
) -> None:
    key = f"{episode}:{kind}"
    data = _load()
    previous = data.get(key) or {}
    data[key] = {
        "status": "UPLOADED",
        "episode": episode,
        "kind": kind,
        "video_id": video_id,
        "privacy": privacy,
        "url": url or f"https://youtu.be/{video_id}",
        "channel_id": channel_id,
        "path": path,
        "qc": qc,
        "attempt": int(previous.get("attempt") or 0) + 1,
        "started": time.time(),
    }
    _save(data)


def fail(episode: str, kind: str, error: str) -> None:
    key = f"{episode}:{kind}"
    data = _load()
    row = data.get(key) or {"episode": episode, "kind": kind}
    row["status"] = "FAILED"
    row["error"] = error[:300]
    data[key] = row
    _save(data)
