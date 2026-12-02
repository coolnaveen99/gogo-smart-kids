"""Turn a script + narration into a long 16:9 video and a vertical Short."""
from __future__ import annotations

import subprocess
from pathlib import Path

from pipeline.art import scene_frame, short_frame
from pipeline.config import (
    BIG_LONG_MAX_S, BIG_LONG_MIN_S, LITTLE_LONG_MAX_S, LITTLE_LONG_MIN_S,
    OUT, SHORT_MAX_S, SHORT_MIN_S,
)
from pipeline.tts import synthesize, write_srt


def _mux(images_txt: Path, audio: Path, dest: Path, size: str) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.check_call(
        [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0", "-i", str(images_txt),
            "-i", str(audio),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30",
            "-vf", f"scale={size}:flags=lanczos,fps=30",
            "-c:a", "aac", "-b:a", "128k",
            "-t", f"{_probe(audio):.3f}",
            "-movflags", "+faststart",
            str(dest),
        ],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def _probe(path: Path) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        text=True,
    ).strip()
    return float(out)


def _pad_short(audio: Path, timed: list[dict], frames: list[Path], work: Path, min_s: float) -> tuple[Path, list[dict], list[Path], float]:
    """Hold the last frame and add silence so a Short reaches the 45s floor."""
    dur = _probe(audio)
    if dur >= min_s or not frames:
        return audio, timed, frames, dur
    pad = (min_s - dur) + 0.05
    sil = work / "end_pad.wav"
    subprocess.check_call(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", f"{pad:.3f}",
         "-c:a", "pcm_s16le", str(sil)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    listing = work / "pad_concat.txt"
    listing.write_text(f"file '{audio.resolve()}'\nfile '{sil.resolve()}'\n", encoding="utf-8")
    padded = work / "narration_padded.wav"
    subprocess.check_call(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(padded)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    last = timed[-1]
    t0 = float(last.get("end") or dur)
    timed = list(timed) + [{"who": "pause", "text": "", "scene": last.get("scene") or "close", "start": t0, "end": t0 + pad}]
    frames = list(frames) + [frames[-1]]
    return padded, timed, frames, _probe(padded)


def _write_concat(timed: list[dict], frames: list[Path], dest: Path, min_dur: float | None = None) -> None:
    lines = []
    total = 0.0
    last_dur = 0.0
    for item, frame in zip(timed, frames):
        dur = max(0.12, float(item["end"]) - float(item["start"]))
        lines.append(f"file '{frame.resolve()}'\n")
        lines.append(f"duration {dur:.3f}\n")
        total += dur
        last_dur = dur
    if min_dur is not None and frames and total < min_dur:
        last_dur = last_dur + (min_dur - total)
        lines[-1] = f"duration {last_dur:.3f}\n"
        total = min_dur
    if frames:
        lines.append(f"file '{frames[-1].resolve()}'\n")
    dest.write_text("".join(lines), encoding="utf-8")


def render_long(ep: dict, script: dict, work: Path) -> tuple[Path, Path, float]:
    lines = list(script["lines"])
    audio, timed, dur = synthesize(lines, work / "tts", ep.get("band") or "big")
    frames_dir = work / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    frames: list[Path] = []
    last = None
    key_prev = None
    for i, item in enumerate(timed):
        scene = item.get("scene") or "classroom"
        who = item.get("who") or "leela"
        text = item.get("text") or ""
        extra = item.get("question") or ""
        key = (scene, who, text, extra)
        path = frames_dir / f"{i:03d}.png"
        if key == key_prev and last is not None:
            path = last
        else:
            scene_frame(ep, scene, who, text, extra).convert("RGB").save(path, quality=90)
        frames.append(path)
        last, key_prev = path, key
    listing = work / "long.txt"
    _write_concat(timed, frames, listing, min_dur=_probe(audio))
    out = OUT / f"{ep['id']}_long.mp4"
    _mux(listing, audio, out, "1920:1080")
    srt = write_srt(timed, OUT / f"{ep['id']}_en.srt")
    return out, srt, dur


def render_short(ep: dict, script: dict, work: Path) -> tuple[Path, float]:
    lines = list(script.get("short_lines") or script["lines"][:6])
    audio, timed, dur = synthesize(lines, work / "short_tts", ep.get("band") or "big")
    # If too long, the first lines still play because mux uses -shortest; prefer 45-60s scripts.
    frames_dir = work / "short_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    frames: list[Path] = []
    for i, item in enumerate(timed):
        path = frames_dir / f"{i:03d}.png"
        short_frame(ep, item.get("scene") or "hook", item.get("who") or "gobika", item.get("text") or "").convert("RGB").save(path, quality=90)
        frames.append(path)
    audio, timed, frames, dur = _pad_short(audio, timed, frames, work, SHORT_MIN_S)
    listing = work / "short.txt"
    _write_concat(timed, frames, listing, min_dur=_probe(audio))
    out = OUT / f"{ep['id']}_short.mp4"
    _mux(listing, audio, out, "1080:1920")
    return out, dur


def duration_ok(kind: str, seconds: float, band: str = "big") -> bool:
    if kind == "short":
        return SHORT_MIN_S <= seconds <= SHORT_MAX_S + 8
    if band == "little":
        return LITTLE_LONG_MIN_S - 15 <= seconds <= LITTLE_LONG_MAX_S + 15
    return BIG_LONG_MIN_S - 15 <= seconds <= BIG_LONG_MAX_S + 15
