"""Remember which GoGo lessons were watched.

Open-source Shorts pipelines read view counts after upload and keep them
beside the queue. The lesson order itself stays the curriculum order.
"""
from __future__ import annotations

import json
from pathlib import Path

from pipeline.config import ROOT

LEARN_PATH = ROOT / "data" / "learn.json"


def load(path: Path = LEARN_PATH) -> dict:
    if not path.is_file():
        return {"views": {}, "posts": [], "scores": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"views": {}, "posts": [], "scores": {}}
    data.setdefault("views", {})
    data.setdefault("posts", [])
    data.setdefault("scores", {})
    return data


def best_series(path: Path = LEARN_PATH) -> str:
    scores = load(path).get("scores") or {}
    if not scores:
        return ""
    return max(scores, key=lambda key: float(scores[key]))


def remember(video_id: str, series: str, path: Path = LEARN_PATH) -> None:
    data = load(path)
    data["views"].setdefault(video_id, 0)
    data["posts"].append({"video_id": video_id, "series": series})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def scores_for(posts: list[dict], views: dict[str, int]) -> dict[str, float]:
    buckets: dict[str, list[int]] = {}
    for post in posts:
        vid = post.get("video_id") or ""
        series = (post.get("series") or "").strip()
        if not vid or not series or vid not in views:
            continue
        buckets.setdefault(series, []).append(int(views[vid]))
    return {key: sum(vals) / len(vals) for key, vals in buckets.items() if vals}


def refresh(youtube, path: Path = LEARN_PATH) -> dict[str, float]:
    data = load(path)
    ids = [p.get("video_id") or "" for p in data["posts"] if p.get("video_id")][-40:]
    if not ids:
        return {}
    resp = youtube.videos().list(part="statistics", id=",".join(ids)).execute()
    for item in resp.get("items") or []:
        data["views"][item["id"]] = int((item.get("statistics") or {}).get("viewCount") or 0)
    data["scores"] = scores_for(data["posts"], {k: int(v) for k, v in data["views"].items()})
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data["scores"]
