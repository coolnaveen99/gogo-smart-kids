"""Turn a script + narration into a long 16:9 video and a vertical Short."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from pipeline.art import scene_frame, short_frame
from pipeline.config import (
    BIG_LONG_MAX_S, BIG_LONG_MIN_S, LITTLE_LONG_MAX_S, LITTLE_LONG_MIN_S,
    TEEN_LONG_MAX_S, TEEN_LONG_MIN_S,
    OUT,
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
    from pipeline.talk3d import assemble_talk
    lines = []
    for item in script["lines"]:
        spoken = (item.get("text") or "").strip()
        if spoken:
            lines.append({
                "who": item.get("who") or "leela",
                "text": spoken,
                "caption": (item.get("caption") or spoken).strip(),
                "scene": int(item["scene"]) if isinstance(item.get("scene"), int) else 1,
                "act": int(item.get("act") or 0),
                "point": item.get("point") or "",
                "visual": item.get("visual") or item.get("keyword") or "",
            })
    lang = ep.get("lang") or "en"
    suffix = "" if lang == "en" else f"_{lang}"
    out = OUT / f"{ep['id']}_long{suffix}.mp4"
    assemble_talk({**ep, "lines": lines, "title_on_screen": ep.get("title") or ""}, out, work / f"talk_long{suffix}", speak=True, wide=True)
    dur = _probe(out)
    srt_path = OUT / f"{ep['id']}_en{suffix}.srt"
    srt = write_srt(
        [{"who": line["who"], "text": line.get("caption") or line["text"], "start": 0, "end": 0} for line in lines],
        srt_path,
    )
    # Prefer the timed captions written beside the render. Those cues are English.
    cues_path = work / f"talk_long{suffix}" / "cues.json"
    if cues_path.is_file():
        data = json.loads(cues_path.read_text(encoding="utf-8"))
        srt = write_srt(data.get("cues") or [], srt_path)
    return out, srt, dur


def render_short(ep: dict, script: dict, work: Path) -> tuple[Path, float]:
    from pipeline.talk3d import assemble_talk
    raw = list(script.get("short_lines") or script.get("lines") or [])
    lines = [{
        "who": item.get("who") or "leela",
        "text": item.get("text") or "",
        "caption": (item.get("caption") or item.get("text") or "").strip(),
        "scene": int(item["scene"]) if isinstance(item.get("scene"), int) else 1,
        "act": int(item.get("act") or 0),
        "point": item.get("point") or "",
        "visual": item.get("visual") or item.get("keyword") or "",
    } for item in raw if (item.get("text") or "").strip()]
    lang = ep.get("lang") or "en"
    suffix = "" if lang == "en" else f"_{lang}"
    out = OUT / f"{ep['id']}_short{suffix}.mp4"
    assemble_talk({**ep, "lines": lines, "title_on_screen": ep.get("short_title") or ep.get("title") or ""}, out, work / f"talk_short{suffix}", speak=True)
    return out, _probe(out)


def duration_ok(kind: str, seconds: float, band: str = "big") -> bool:
    if kind == "short":
        return 20 <= seconds <= 60
    if band == "teen":
        return TEEN_LONG_MIN_S - 15 <= seconds <= TEEN_LONG_MAX_S + 15
    if band == "little":
        return LITTLE_LONG_MIN_S - 15 <= seconds <= LITTLE_LONG_MAX_S + 15
    return BIG_LONG_MIN_S - 15 <= seconds <= BIG_LONG_MAX_S + 15
