"""Reject a file before it spends YouTube upload quota."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path


class MediaQcError(RuntimeError):
    """The media file is missing, tiny, silent, or the wrong length."""


def probe_media(path: Path) -> dict:
    raw = subprocess.check_output(
        [
            "ffprobe", "-v", "error", "-show_entries",
            "format=duration,size:stream=codec_type,width,height",
            "-of", "json", str(path),
        ],
        text=True,
    )
    return json.loads(raw)


def assert_media_ok(
    path: Path,
    *,
    min_seconds: float = 3.0,
    max_seconds: float = 20 * 60,
    short: bool = False,
) -> float:
    if not path.is_file():
        raise MediaQcError(f"missing file: {path}")
    size = path.stat().st_size
    if size < 20_000:
        raise MediaQcError(f"{path.name} is only {size} bytes")
    try:
        info = probe_media(path)
    except (subprocess.CalledProcessError, json.JSONDecodeError, OSError) as exc:
        raise MediaQcError(f"ffprobe failed for {path.name}") from exc
    streams = info.get("streams") or []
    kinds = {s.get("codec_type") for s in streams}
    if "video" not in kinds or "audio" not in kinds:
        raise MediaQcError(f"{path.name} needs both a video and an audio stream")
    for stream in streams:
        if stream.get("codec_type") != "video":
            continue
        width, height = stream.get("width"), stream.get("height")
        if not width or not height:
            continue
        width, height = int(width), int(height)
        if short and height < width:
            raise MediaQcError(f"{path.name} is {width}x{height}; a Short must be portrait")
        if not short and width < height:
            raise MediaQcError(f"{path.name} is {width}x{height}; a long video must be landscape")
        break
    try:
        dur = float((info.get("format") or {}).get("duration") or 0)
    except (TypeError, ValueError) as exc:
        raise MediaQcError("duration unreadable") from exc
    if dur < min_seconds or dur > max_seconds:
        raise MediaQcError(f"{path.name} duration {dur:.2f}s is outside {min_seconds:.0f}-{max_seconds:.0f}s")
    return dur


def assert_captions_ok(path: Path) -> None:
    """Reject a subtitle file whose times are missing or run backwards."""
    if not path.is_file() or path.stat().st_size < 8:
        raise MediaQcError(f"captions missing: {path.name}")
    text = path.read_text(encoding="utf-8", errors="replace")
    rows = re.findall(
        r"(\d+):(\d+):(\d+),(\d+)\s*-->\s*(\d+):(\d+):(\d+),(\d+)",
        text,
    )
    if not rows:
        raise MediaQcError(f"{path.name} has no caption timestamps")

    def _ms(h: str, m: str, s: str, ms: str) -> int:
        return ((int(h) * 60 + int(m)) * 60 + int(s)) * 1000 + int(ms)

    for row in rows:
        if _ms(*row[:4]) >= _ms(*row[4:]):
            raise MediaQcError(f"{path.name} has a caption that ends before it starts")


def audio_levels(path: Path) -> tuple[float | None, float | None]:
    """Mean and peak loudness in dB. None when ffmpeg cannot measure them."""
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    text = proc.stderr or ""
    mean = re.search(r"mean_volume:\s*(-?[\d.]+)\s*dB", text)
    peak = re.search(r"max_volume:\s*(-?[\d.]+)\s*dB", text)
    return (float(mean.group(1)) if mean else None, float(peak.group(1)) if peak else None)


def write_qc_report(path: Path, srt: Path | None = None, *, short: bool = False) -> dict:
    """Run every required check and save the result next to the video.

    A failed check is stored, then raised. Nothing here is warning-only.
    """
    report: dict = {"file": path.name, "ok": False, "checks": []}
    dest = path.with_suffix(".qc.json")
    try:
        dur = assert_media_ok(path, max_seconds=90 if short else 20 * 60, short=short)
        report["checks"].append({"name": "media", "ok": True, "duration": dur})
        if srt is not None:
            assert_captions_ok(srt)
            report["checks"].append({"name": "captions", "ok": True})
        mean, peak = audio_levels(path)
        if mean is None or peak is None:
            raise MediaQcError(f"{path.name} loudness could not be measured")
        if mean < -38:
            raise MediaQcError(f"{path.name} mean loudness {mean:.1f} dB is too quiet")
        if peak > -0.1:
            raise MediaQcError(f"{path.name} peak {peak:.1f} dB is clipping")
        report["checks"].append({"name": "loudness", "ok": True, "mean_db": mean, "peak_db": peak})
        report["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        report["ok"] = True
    except MediaQcError as exc:
        report["error"] = str(exc)
        dest.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        raise
    dest.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report
