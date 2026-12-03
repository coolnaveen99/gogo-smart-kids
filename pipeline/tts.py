"""Speak each line with a per-character edge-tts voice and build one audio file + SRT."""
from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path

import edge_tts

from pipeline.config import VOICES

GAP = 0.35
QUIZ_PAUSE = 1.5


def _probe(path: Path) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        text=True,
    ).strip()
    return float(out)


def _silence(path: Path, seconds: float) -> None:
    subprocess.check_call(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", f"{seconds:.3f}",
         "-c:a", "pcm_s16le", str(path)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


async def _speak(text: str, voice: dict, dest: Path) -> None:
    comm = edge_tts.Communicate(
        text, voice=voice["name"], rate=voice.get("rate") or "+0%",
        pitch=voice.get("pitch") or "+0Hz", volume=voice.get("volume") or "+0%",
        connect_timeout=10, receive_timeout=60, max_retries=3,
    )
    try:
        await comm.save(str(dest))
    except Exception:
        fb = dict(voice)
        fb["name"] = voice.get("fallback") or voice["name"]
        await edge_tts.Communicate(
            text, voice=fb["name"], rate=fb.get("rate") or "+0%",
            pitch=fb.get("pitch") or "+0Hz", volume=fb.get("volume") or "+0%",
            connect_timeout=10, receive_timeout=60, max_retries=3,
        ).save(str(dest))


def _to_wav(src: Path, dest: Path) -> None:
    subprocess.check_call(
        ["ffmpeg", "-y", "-i", str(src), "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", str(dest)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def _ts(sec: float) -> str:
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h:02d}:{m:02d}:{s:06.3f}".replace(".", ",")


def _ease(rate: str, delta: int) -> str:
    number = int(str(rate).replace("%", "") or "0")
    number = max(-14, min(8, number + delta))
    return f"{number:+d}%"


def voices_for(band: str = "big") -> dict:
    out = {k: dict(v) for k, v in VOICES.items()}
    if band == "little":
        for v in out.values():
            v["rate"] = _ease(v.get("rate") or "+0%", -4)
    return out


def synthesize(lines: list[dict], work: Path, band: str = "big") -> tuple[Path, list[dict], float]:
    """Return (audio.wav, timed lines, duration). Each timed item has start, end, text, who, scene."""
    work.mkdir(parents=True, exist_ok=True)
    voices = voices_for(band)
    wavs: list[Path] = []
    timed: list[dict] = []
    t = 0.0
    loop = asyncio.new_event_loop()
    try:
        for i, line in enumerate(lines):
            who = line.get("who") or "leela"
            scene = line.get("scene") or "classroom"
            text = (line.get("text") or "").strip()
            if who == "pause" or (not text and line.get("seconds")):
                secs = float(line.get("seconds") or QUIZ_PAUSE)
                sil = work / f"p{i:03d}.wav"
                _silence(sil, secs)
                timed.append({**line, "start": t, "end": t + secs, "text": text, "who": who, "scene": scene})
                t += secs
                wavs.append(sil)
                continue
            if not text:
                continue
            voice = voices.get(who) or voices["leela"]
            mp3 = work / f"l{i:03d}.mp3"
            wav = work / f"l{i:03d}.wav"
            loop.run_until_complete(_speak(text, voice, mp3))
            _to_wav(mp3, wav)
            dur = _probe(wav)
            timed.append({**line, "start": t, "end": t + dur + GAP, "text": text, "who": who, "scene": scene})
            t += dur
            wavs.append(wav)
            gap = work / f"g{i:03d}.wav"
            _silence(gap, GAP)
            t += GAP
            wavs.append(gap)
    finally:
        loop.close()

    listing = work / "concat.txt"
    listing.write_text("".join(f"file '{p.resolve()}'\n" for p in wavs), encoding="utf-8")
    audio = work / "narration.wav"
    subprocess.check_call(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(audio)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    return audio, timed, _probe(audio)


def write_srt(timed: list[dict], dest: Path) -> Path:
    blocks = []
    n = 1
    for item in timed:
        text = (item.get("text") or "").strip()
        if not text:
            continue
        blocks.append(f"{n}\n{_ts(item['start'])} --> {_ts(item['end'])}\n{text}\n")
        n += 1
    dest.write_text("\n".join(blocks) + "\n", encoding="utf-8")
    return dest
