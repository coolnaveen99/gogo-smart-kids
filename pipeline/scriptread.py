"""Read a script aloud and return the moment each word is spoken.

Uses the edge-tts WordBoundary stream (100-nanosecond ticks). Mouth shapes
are a small viseme map so a stage can open and close with the line. If the
service returns audio but no word marks, timings are spread evenly across
the real duration so captions still track the voice.
"""
from __future__ import annotations

import asyncio
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

TICKS_PER_SECOND = 10_000_000


@dataclass(frozen=True)
class Word:
    text: str
    start: float
    end: float
    viseme: str


def ticks_to_seconds(ticks: float) -> float:
    return float(ticks) / TICKS_PER_SECOND


def viseme_for(token: str) -> str:
    """Map a spoken token to a mouth shape: rest, mm, ff, ah, ee, oh."""
    letters = [c for c in (token or "").lower() if c.isalpha()]
    if not letters:
        return "rest"
    for ch in reversed(letters):
        if ch in "aeiouy":
            if ch == "a":
                return "ah"
            if ch in "ou":
                return "oh"
            return "ee"
    last = letters[-1]
    if last in "mbp":
        return "mm"
    if last in "fv":
        return "ff"
    return "rest"


def even_words(text: str, duration: float, start: float = 0.0) -> list[Word]:
    tokens = [t for t in (text or "").split() if t]
    if not tokens:
        return []
    duration = max(0.2, float(duration))
    step = duration / len(tokens)
    words: list[Word] = []
    for i, token in enumerate(tokens):
        a = start + i * step
        b = start + (i + 1) * step
        words.append(Word(token, a, max(a + 0.04, b - 0.02), viseme_for(token)))
    return words


def _probe(path: Path) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        text=True,
    ).strip()
    return float(out)


async def _stream(text: str, voice: dict, dest: Path) -> list[Word]:
    import edge_tts

    dest.parent.mkdir(parents=True, exist_ok=True)
    name = voice["name"]
    rate = voice.get("rate") or "+0%"
    pitch = voice.get("pitch") or "+0Hz"
    try:
        comm = edge_tts.Communicate(
            text, name, rate=rate, pitch=pitch, volume=voice.get("volume") or "+0%",
            boundary="WordBoundary", connect_timeout=10, receive_timeout=60, max_retries=3,
        )
        audio = bytearray()
        words: list[Word] = []
        async for chunk in comm.stream():
            kind = chunk.get("type")
            if kind == "audio":
                audio += chunk.get("data") or b""
            elif kind == "WordBoundary":
                token = (chunk.get("text") or "").strip()
                if not token:
                    continue
                start = ticks_to_seconds(chunk.get("offset") or 0)
                end = start + ticks_to_seconds(chunk.get("duration") or 0)
                if end <= start:
                    end = start + 0.05
                words.append(Word(token, start, end, viseme_for(token)))
        if not audio:
            raise RuntimeError("no audio")
        dest.write_bytes(audio)
        return words
    except Exception:
        fallback = voice.get("fallback") or name
        comm = edge_tts.Communicate(
            text, fallback, rate=rate, pitch=pitch, volume=voice.get("volume") or "+0%",
            boundary="WordBoundary", connect_timeout=10, receive_timeout=60, max_retries=3,
        )
        await comm.save(str(dest))
        return []


def spoken_clauses(text: str) -> list[str]:
    """Split on a sentence so a breath can sit between them. One clause stays whole."""
    parts = re.split(r"(?<=[.!?])\s+", (text or "").strip())
    return [part.strip() for part in parts if part.strip()]


def _silence_wav(path: Path, seconds: float) -> None:
    subprocess.check_call(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", f"{seconds:.3f}", "-c:a", "pcm_s16le", str(path)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def _mp3_to_wav(src: Path, dest: Path) -> None:
    subprocess.check_call(
        ["ffmpeg", "-y", "-i", str(src), "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", str(dest)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def read_line(text: str, voice: dict, dest_mp3: Path) -> tuple[list[Word], float]:
    """Speak one line. Returns word timings relative to the start of this line, and duration."""
    text = (text or "").strip()
    if not text:
        raise ValueError("empty line")
    clauses = spoken_clauses(text)
    if len(clauses) <= 1:
        words = asyncio.run(_stream(text, voice, dest_mp3))
        dur = _probe(dest_mp3)
        if not words:
            words = even_words(text, dur)
        return words, dur
    words: list[Word] = []
    wavs: list[Path] = []
    cursor = 0.0
    breath = 0.16
    for index, clause in enumerate(clauses):
        mp3 = dest_mp3.with_name(f"{dest_mp3.stem}_{index}.mp3")
        wav = dest_mp3.with_name(f"{dest_mp3.stem}_{index}.wav")
        part = asyncio.run(_stream(clause, voice, mp3))
        _mp3_to_wav(mp3, wav)
        dur = _probe(wav)
        if not part:
            part = even_words(clause, dur)
        words.extend(Word(w.text, w.start + cursor, w.end + cursor, w.viseme) for w in part)
        wavs.append(wav)
        cursor += dur
        if index != len(clauses) - 1:
            gap = dest_mp3.with_name(f"{dest_mp3.stem}_breath_{index}.wav")
            _silence_wav(gap, breath)
            wavs.append(gap)
            cursor += breath
    listing = dest_mp3.with_suffix(".txt")
    listing.write_text("".join(f"file '{p.resolve()}'\n" for p in wavs), encoding="utf-8")
    subprocess.check_call(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-c:a", "libmp3lame", "-q:a", "4", str(dest_mp3)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    return words, _probe(dest_mp3)


def with_script_tokens(text: str, words: list[Word]) -> list[Word]:
    """Use the script's spelling when the speech service still returned one token per word."""
    tokens = [t for t in (text or "").split() if t]
    if len(tokens) != len(words):
        return list(words)
    return [Word(tok, w.start, w.end, w.viseme) for tok, w in zip(tokens, words)]


def shift_words(words: list[Word], offset: float) -> list[Word]:
    return [Word(w.text, w.start + offset, w.end + offset, w.viseme) for w in words]


def active_viseme(words: list[Word], now: float) -> str:
    for w in words:
        if w.start - 0.03 <= now <= w.end + 0.04:
            return w.viseme
    return "rest"
