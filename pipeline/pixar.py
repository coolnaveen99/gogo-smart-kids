"""Render a Short the way the open-source 3D pipelines do.

Wan2.1 (Apache-2.0) makes one shot from the prompt. SadTalker (Apache-2.0)
moves the speaker's own face from the voice. Neither is vendored here: the
weights are large and need a GPU. If WAN_HOME or SADTALKER_HOME points at a
checkout, that tool renders the lesson. Otherwise the cast drawing is used.

PIXAR_CMD, when set, is a full program used in tests and on the daily box:
  PIXAR_CMD --prompt "..." --image portrait.jpg --out clip.mp4 --width 1080 --height 1920
It must create --out. An optional --audio wav is added when the line has voice.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from pipeline.config import ROOT

CAST_IMAGE = {
    "gobika": ROOT / "assets" / "3d" / "gobika_rest.jpg",
    "gokul": ROOT / "assets" / "3d" / "gokul_rest.jpg",
    "leela": ROOT / "assets" / "3d" / "leela_rest.jpg",
}


def backend() -> str | None:
    if os.environ.get("PIXAR_CMD", "").strip():
        return "cmd"
    home = os.environ.get("WAN_HOME", "").strip()
    if home and (Path(home) / "generate.py").is_file():
        return "wan"
    home = os.environ.get("SADTALKER_HOME", "").strip()
    if home and (Path(home) / "inference.py").is_file():
        return "sadtalker"
    return None


def _run(cmd: list[str], cwd: Path | None = None) -> None:
    subprocess.check_call(cmd, cwd=str(cwd) if cwd else None, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _newest_mp4(folder: Path, before: set[Path]) -> Path | None:
    found = [p for p in folder.rglob("*.mp4") if p.resolve() not in before and p.stat().st_size > 1000]
    if not found:
        return None
    return max(found, key=lambda p: p.stat().st_mtime)


def _one_cmd(prompt: str, image: Path, dest: Path, audio: Path | None) -> None:
    cmd = os.environ["PIXAR_CMD"].split()
    cmd += ["--prompt", prompt, "--image", str(image), "--out", str(dest), "--width", "1080", "--height", "1920"]
    if audio is not None and audio.is_file():
        cmd += ["--audio", str(audio)]
    _run(cmd)


def _one_wan(prompt: str, dest: Path, work: Path) -> Path | None:
    home = Path(os.environ["WAN_HOME"])
    ckpt = os.environ.get("WAN_CKPT", "").strip() or str(home / "Wan2.1-T2V-1.3B")
    before = {p.resolve() for p in work.rglob("*.mp4")}
    _run(
        [
            sys.executable, str(home / "generate.py"),
            "--task", os.environ.get("WAN_TASK", "t2v-1.3B"),
            "--size", "480*832",
            "--ckpt_dir", ckpt,
            "--prompt", prompt,
        ],
        cwd=work,
    )
    made = _newest_mp4(work, before)
    if made is None:
        return None
    if made.resolve() != dest.resolve():
        dest.write_bytes(made.read_bytes())
    return dest


def _one_sadtalker(image: Path, audio: Path, dest: Path, work: Path) -> Path | None:
    home = Path(os.environ["SADTALKER_HOME"])
    out = work / "sadtalker"
    out.mkdir(parents=True, exist_ok=True)
    before = {p.resolve() for p in out.rglob("*.mp4")}
    _run(
        [
            sys.executable, str(home / "inference.py"),
            "--driven_audio", str(audio),
            "--source_image", str(image),
            "--result_dir", str(out),
            "--enhancer", "gfpgan",
        ],
        cwd=home,
    )
    made = _newest_mp4(out, before)
    if made is None:
        return None
    dest.write_bytes(made.read_bytes())
    return dest


def _line_audio(text: str, who: str, dest: Path) -> Path | None:
    try:
        from pipeline.config import VOICES
        from pipeline.tts import read_line
    except Exception:
        return None
    voice = VOICES.get(who) or VOICES.get("leela")
    if not voice:
        return None
    mp3 = dest.with_suffix(".mp3")
    read_line(text, voice, mp3)
    _run(["ffmpeg", "-y", "-i", str(mp3), "-ac", "1", "-ar", "16000", str(dest)])
    return dest


def _concat(parts: list[Path], dest: Path) -> None:
    listing = dest.with_suffix(".txt")
    listing.write_text("".join(f"file '{p.resolve()}'\n" for p in parts), encoding="utf-8")
    dest.parent.mkdir(parents=True, exist_ok=True)
    _run(
        [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
            "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=24,format=yuv420p",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an", str(dest),
        ]
    )


def try_pixar(ep: dict, lines: list[dict], dest: Path, work: Path, *, speak: bool = True) -> Path | None:
    """Return a vertical mp4, or None when no open-source generator is installed."""
    kind = backend()
    if kind is None:
        return None
    from pipeline.shotprompt import shot_prompt

    work.mkdir(parents=True, exist_ok=True)
    parts: list[Path] = []
    spoken = [line for line in lines if (line.get("text") or "").strip()][:8]
    if not spoken:
        return None
    try:
        for index, line in enumerate(spoken):
            who = line.get("who") or "leela"
            image = CAST_IMAGE.get(who) or CAST_IMAGE["leela"]
            clip = work / f"shot_{index:02d}.mp4"
            prompt = shot_prompt(ep, line)
            if kind == "cmd":
                audio = None
                if speak:
                    audio = _line_audio(line["text"], who, work / f"shot_{index:02d}.wav")
                _one_cmd(prompt, image, clip, audio)
            elif kind == "wan":
                if _one_wan(prompt, clip, work / f"wan_{index:02d}") is None:
                    return None
            else:
                audio = _line_audio(line["text"], who, work / f"shot_{index:02d}.wav") if speak else None
                if audio is None or _one_sadtalker(image, audio, clip, work / f"sad_{index:02d}") is None:
                    return None
            if not clip.is_file() or clip.stat().st_size < 1000:
                return None
            parts.append(clip)
        _concat(parts, dest)
    except (subprocess.CalledProcessError, OSError):
        return None
    if not dest.is_file() or dest.stat().st_size < 1000:
        return None
    return dest
