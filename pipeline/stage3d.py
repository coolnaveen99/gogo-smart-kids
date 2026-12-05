"""Cinematic classroom stage for GoGo Smart Kids.

Locked cutouts (Gobika, Gokul Raam, Ms. Leela) stand on a soft-lit set with
depth, a slow dolly, and a reading light driven by word timings. Original
characters only. This is the guaranteed render when Flow motion clips are
not on disk. It does not copy a film studio's assets or characters.
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from pipeline.config import CUTOUTS, FONT_BOLD, VOICES
from pipeline.scriptread import Word, active_viseme, even_words, read_line, shift_words, with_script_tokens

W, H, FPS = 1080, 1920, 12
MARGIN_L, MARGIN_R, MARGIN_V = 70, 240, 340

_SPRITES: dict[tuple, np.ndarray] = {}
_BG: np.ndarray | None = None


def _run(cmd: list[str]) -> None:
    subprocess.check_call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _probe(path: Path) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        text=True,
    ).strip()
    return float(out)


def _sphere(diameter: int, rgb: tuple[int, int, int]) -> np.ndarray:
    d = max(8, int(diameter))
    yy, xx = np.mgrid[0:d, 0:d]
    cx = (d - 1) / 2.0
    r = d / 2.0
    dx = (xx - cx) / r
    dy = (yy - cx) / r
    mask = (dx * dx + dy * dy) <= 1.0
    nz = np.sqrt(np.clip(1.0 - np.clip(dx * dx + dy * dy, 0, 1), 0, 1))
    light = np.clip(0.28 + 0.85 * np.clip(-dx * 0.45 - dy * 0.65 + nz * 0.55, 0, 1), 0, 1)
    img = np.zeros((d, d, 4), np.uint8)
    colour = np.array(rgb, np.float32)
    shaded = np.clip(colour * light[..., None], 0, 255).astype(np.uint8)
    img[:, :, :3] = np.where(mask[..., None], shaded, 0)
    img[:, :, 3] = np.where(mask, 255, 0).astype(np.uint8)
    edge = (dx * dx + dy * dy) > 0.82
    img[:, :, 3] = np.where(mask & edge, 180, img[:, :, 3])
    return img


def _classroom() -> np.ndarray:
    global _BG
    if _BG is not None:
        return _BG
    img = np.zeros((H, W, 3), np.float32)
    horizon = int(H * 0.40)
    sky_top = np.array([255, 206, 150], np.float32)
    sky_hor = np.array([255, 244, 226], np.float32)
    for y in range(horizon):
        t = y / max(1, horizon)
        img[y] = sky_top * (1 - t) + sky_hor * t
    wall_a = np.array([214, 232, 240], np.float32)
    wall_b = np.array([168, 206, 222], np.float32)
    wall_end = int(H * 0.52)
    for y in range(horizon, wall_end):
        t = (y - horizon) / max(1, wall_end - horizon)
        img[y] = wall_a * (1 - t) + wall_b * t
    # Chalk board, slightly inset so it reads as a flat surface in the room.
    board = (int(W * 0.18), int(H * 0.14), int(W * 0.82), int(H * 0.36))
    img[board[1]:board[3], board[0]:board[2]] = (46, 110, 84)
    img[board[1]:board[1] + 10, board[0]:board[2]] = (92, 64, 40)
    img[board[3] - 10:board[3], board[0]:board[2]] = (92, 64, 40)
    floor = np.array([186, 132, 84], np.float32)
    for y in range(wall_end, H):
        t = (y - wall_end) / max(1, H - wall_end)
        img[y] = floor * (0.62 + 0.42 * t)
        if y % max(1, int(18 + t * 70)) < 2:
            img[y] *= 0.86
    # Window light from the left.
    glow = np.linspace(1.0, 0.0, W)[None, :] * 0.10
    img *= (1.0 + glow[..., None])
    _BG = np.clip(img, 0, 255).astype(np.uint8)
    return _BG


def _sprite(name: str, height: int) -> np.ndarray:
    height = max(40, int(height))
    key = (name, height)
    hit = _SPRITES.get(key)
    if hit is not None:
        return hit
    path = CUTOUTS / f"{name}.png"
    if not path.is_file():
        img = _sphere(height, (240, 180, 140))
        _SPRITES[key] = img
        return img
    im = Image.open(path).convert("RGBA")
    w = max(1, int(im.width * height / im.height))
    im = im.resize((w, height), Image.Resampling.LANCZOS)
    arr = np.asarray(im)
    _SPRITES[key] = arr
    return arr


def _paste(base: np.ndarray, sprite: np.ndarray, x: int, y: int) -> None:
    sh, sw = sprite.shape[:2]
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(base.shape[1], x + sw), min(base.shape[0], y + sh)
    if x0 >= x1 or y0 >= y1:
        return
    crop = sprite[y0 - y:y0 - y + (y1 - y0), x0 - x:x0 - x + (x1 - x0)]
    alpha = crop[:, :, 3:4].astype(np.float32) / 255.0
    if float(alpha.max()) <= 0:
        return
    rgb = crop[:, :, :3].astype(np.float32)
    dst = base[y0:y1, x0:x1].astype(np.float32)
    base[y0:y1, x0:x1] = np.clip(rgb * alpha + dst * (1.0 - alpha), 0, 255).astype(np.uint8)


def _shadow(base: np.ndarray, cx: int, cy: int, rx: int, ry: int) -> None:
    x0, x1 = max(0, cx - rx), min(W, cx + rx)
    y0, y1 = max(0, cy - ry), min(H, cy + ry)
    if x0 >= x1 or y0 >= y1:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1]
    dx = (xx - cx) / max(1, rx)
    dy = (yy - cy) / max(1, ry)
    a = np.clip(1.0 - (dx * dx + dy * dy), 0, 1) * 0.38
    dst = base[y0:y1, x0:x1].astype(np.float32)
    base[y0:y1, x0:x1] = np.clip(dst * (1.0 - a[..., None]), 0, 255).astype(np.uint8)


def _props(scene: int) -> list[np.ndarray]:
    palettes = [
        [(232, 86, 74), (86, 170, 96), (70, 130, 210), (240, 200, 70)],
        [(255, 176, 64), (120, 90, 200), (80, 180, 170)],
        [(240, 120, 90), (90, 160, 220)],
    ]
    colours = palettes[(max(1, scene) - 1) % len(palettes)]
    count = 2 + (scene % 3)
    return [_sphere(70 + (i * 17) % 40, colours[i % len(colours)]) for i in range(count)]


_PROP_CACHE: dict[int, list[np.ndarray]] = {}


def render_frame(now: float, speaker: str, viseme: str, scene: int, line_words: list[Word], title: str | None) -> np.ndarray:
    frame = _classroom().copy()
    dolly = 1.0 + 0.015 * math.sin(now * 0.7)
    props = _PROP_CACHE.setdefault(scene, _props(scene))
    table_y = int(H * 0.62)
    for i, prop in enumerate(props):
        px = int(W * (0.22 + 0.12 * i)) + int(6 * math.sin(now + i))
        bob = int(4 * math.sin(now * 1.4 + i))
        _paste(frame, prop, px, table_y - prop.shape[0] + bob)

    order = ["leela", "gobika", "gokul"]
    slots = {
        "leela": (0.50, 780),
        "gobika": (0.27, 700),
        "gokul": (0.76, 640),
    }
    if speaker not in slots:
        speaker = "leela"
    # Paint the speaker last so they step in front of the others.
    order.sort(key=lambda name: 1 if name == speaker else 0)
    for name in order:
        cx, height = slots[name]
        talking = name == speaker and viseme != "rest"
        if name == speaker:
            height = int(height * 1.08 * dolly)
            cy_shift = -30
        else:
            height = int(height * 0.96)
            cy_shift = 10
        sprite = _sprite(name, height)
        x = int(W * cx - sprite.shape[1] / 2 + (10 if talking else 0) * math.sin(now * 2.2))
        feet = int(H * 0.78) + cy_shift
        y = feet - sprite.shape[0]
        _shadow(frame, x + sprite.shape[1] // 2, feet - 8, sprite.shape[1] // 3, 18)
        _paste(frame, sprite, x, y)
        if talking:
            # A small lamp on the floor marks who is reading. Not a drawn-on mouth:
            # the cutouts already have faces, and a fake mouth would sit in the wrong place.
            lamp = int(18 + 10 * (0 if viseme == "mm" else 1))
            _shadow(frame, x + sprite.shape[1] // 2, feet + 6, lamp, 8)

    im = Image.fromarray(frame, "RGB")
    draw = ImageDraw.Draw(im)
    font = ImageFont.truetype(str(FONT_BOLD), 52)
    if title and now < 2.2:
        _stroke(draw, title, font, (W // 2, 120), (255, 255, 255), anchor="mm")
    if line_words:
        _draw_words(draw, line_words, now, font)
    return np.asarray(im)


def _stroke(draw: ImageDraw.ImageDraw, text: str, font, xy, fill, anchor="lt") -> None:
    x, y = xy
    for ox, oy in ((-3, 0), (3, 0), (0, -3), (0, 3), (-2, -2), (2, 2)):
        draw.text((x + ox, y + oy), text, font=font, fill=(16, 16, 16), anchor=anchor)
    draw.text((x, y), text, font=font, fill=fill, anchor=anchor)


def _draw_words(draw: ImageDraw.ImageDraw, words: list[Word], now: float, font) -> None:
    space = draw.textlength(" ", font=font)
    limit = W - MARGIN_L - MARGIN_R
    lines: list[list[Word]] = []
    cur: list[Word] = []
    width = 0.0
    for w in words:
        sz = draw.textlength(w.text, font=font)
        add = sz if not cur else space + sz
        if cur and width + add > limit:
            lines.append(cur)
            cur, width = [w], sz
        else:
            cur.append(w)
            width += add
    if cur:
        lines.append(cur)
    # Keep the block below the characters' feet. Long lines used to start
    # too high and sit on their shoes.
    block_h = 64 * max(1, len(lines))
    y = H - MARGIN_V - block_h
    floor = int(H * 0.785)
    if y < floor:
        y = floor
    for row in lines:
        x = float(MARGIN_L)
        for w in row:
            active = (w.start - 0.05) <= now <= (w.end + 0.06)
            colour = (255, 220, 50) if active else (255, 255, 255)
            _stroke(draw, w.text, font, (int(x), int(y)), colour)
            x += draw.textlength(w.text, font=font) + space
        y += 64


def _silence(path: Path, seconds: float) -> None:
    _run([
        "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
        "-t", f"{max(0.05, seconds):.3f}", "-c:a", "pcm_s16le", str(path),
    ])


def _to_wav(src: Path, dest: Path) -> None:
    _run(["ffmpeg", "-y", "-i", str(src), "-ac", "1", "-ar", "48000", "-c:a", "pcm_s16le", str(dest)])


def build_read(ep: dict, work: Path, *, speak: bool, fit: bool = True) -> tuple[list[dict], Path, float]:
    """Return cues, mixed voice wav, duration. Each cue has start, end, text, who, scene, words."""
    work.mkdir(parents=True, exist_ok=True)
    lines = list(ep.get("lines") or [])
    voices = ep.get("voices") if isinstance(ep.get("voices"), dict) else VOICES
    pieces: list[dict] = []
    for i, line in enumerate(lines):
        spoken = (line.get("text") or "").strip()
        if not spoken:
            continue
        caption = (line.get("caption") or spoken).strip()
        who = line.get("who") or "leela"
        if speak:
            mp3 = work / f"line_{i:02d}.mp3"
            rel, dur = read_line(spoken, voices.get(who) or voices.get("leela") or VOICES["leela"], mp3)
            wav = work / f"line_{i:02d}.wav"
            _to_wav(mp3, wav)
        else:
            dur = max(0.9, 0.36 * len(spoken.split()))
            rel = even_words(spoken, dur)
            wav = work / f"line_{i:02d}.wav"
            _silence(wav, dur)
        # On-screen words and the SRT stay English even when the voice is not.
        if caption != spoken:
            rel = even_words(caption, dur)
        pieces.append({
            "who": who,
            "text": caption,
            "spoken": spoken,
            "scene": int(line.get("scene") or min(i + 1, 8)),
            "act": int(line.get("act") or 0),
            "dur": dur,
            "wav": wav,
            "rel": rel,
        })
    if not pieces:
        raise RuntimeError("script has no spoken lines")
    speech = sum(p["dur"] for p in pieces)
    room = 56.0 - speech
    gap = 0.12 if room < 0 else max(0.12, min(0.28, room / (len(pieces) + 1)))
    lead = min(0.45, gap)
    cursor = lead
    cues: list[dict] = []
    parts: list[Path] = []
    if lead > 0.05:
        sil = work / "lead.wav"
        _silence(sil, lead)
        parts.append(sil)
    for i, piece in enumerate(pieces):
        rel = piece["rel"]
        if not (piece.get("spoken") and piece["spoken"] != piece["text"]):
            rel = with_script_tokens(piece["text"], rel)
        words = shift_words(rel, cursor)
        cues.append({
            "who": piece["who"],
            "text": piece["text"],
            "spoken": piece.get("spoken") or piece["text"],
            "scene": piece["scene"],
            "act": int(piece.get("act") or 0),
            "start": cursor,
            "end": cursor + piece["dur"],
            "words": [{"text": w.text, "start": w.start, "end": w.end, "viseme": w.viseme} for w in words],
        })
        parts.append(piece["wav"])
        cursor += piece["dur"]
        if i != len(pieces) - 1:
            # A question needs a beat so a child can answer before the next line.
            this_gap = gap
            if piece["text"].rstrip().endswith("?") and room >= 0:
                this_gap = max(gap, 0.65)
            sil = work / f"gap_{i:02d}.wav"
            _silence(sil, this_gap)
            parts.append(sil)
            cursor += this_gap
    end_hold = 0.8 if speech > 50 else 1.3
    sil = work / "tail.wav"
    _silence(sil, end_hold)
    parts.append(sil)
    cursor += end_hold
    listing = work / "voice_concat.txt"
    listing.write_text("".join(f"file '{p.resolve()}'\n" for p in parts), encoding="utf-8")
    voice = work / "voice.wav"
    _run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(voice)])
    trimmed = work / "voice_trim.wav"
    _run(["ffmpeg", "-y", "-i", str(voice), "-t", f"{cursor:.3f}", "-c", "copy", str(trimmed)])
    if fit:
        trimmed, cursor = _fit_short(trimmed, cues, cursor, work)
    return cues, trimmed, cursor


def _fit_short(voice: Path, cues: list[dict], duration: float, work: Path) -> tuple[Path, float]:
    """YouTube Shorts in this pipeline must stay under 60s. Speed the read, don't cut the lesson."""
    limit = 58.0
    if duration <= limit + 0.4:
        return voice, duration
    factor = duration / limit
    filters = []
    left = factor
    while left > 2.0:
        filters.append("atempo=2.0")
        left /= 2.0
    filters.append(f"atempo={left:.4f}")
    sped = work / "voice_short.wav"
    _run(["ffmpeg", "-y", "-i", str(voice), "-filter:a", ",".join(filters), str(sped)])
    scale = limit / duration
    for cue in cues:
        cue["start"] *= scale
        cue["end"] *= scale
        for word in cue["words"]:
            word["start"] *= scale
            word["end"] *= scale
    return sped, _probe(sped)


def _words(raw: list[dict]) -> list[Word]:
    return [Word(w["text"], float(w["start"]), float(w["end"]), w.get("viseme") or "rest") for w in raw]


def assemble_stage(ep: dict, out: Path, work: Path, *, speak: bool = True) -> list[dict]:
    cues, voice, duration = build_read(ep, work, speak=speak)
    nframes = max(1, int(math.ceil(duration * FPS)))
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "pipe:0",
        "-i", str(voice),
        "-t", f"{duration:.3f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-ac", "2", "-ar", "48000",
        "-movflags", "+faststart", str(out),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    assert proc.stdin is not None
    title = ep.get("title_on_screen") or ""
    try:
        for i in range(nframes):
            now = i / FPS
            cue = None
            for c in cues:
                if c["start"] - 0.05 <= now <= c["end"] + 0.12:
                    cue = c
            if cue is None and cues:
                cue = cues[0] if now < cues[0]["start"] else cues[-1]
            words = _words(cue["words"]) if cue else []
            speaker = (cue or {}).get("who") or "leela"
            scene = int((cue or {}).get("scene") or 1)
            vis = active_viseme(words, now)
            frame = render_frame(now, speaker, vis, scene, words if cue and now >= cue["start"] - 0.02 else [], title)
            proc.stdin.write(np.ascontiguousarray(frame).tobytes())
    finally:
        proc.stdin.close()
        code = proc.wait()
    if code != 0 or not out.is_file():
        raise RuntimeError(f"stage encode failed ({code})")
    (work / "cues.json").write_text(json.dumps(cues, indent=2), encoding="utf-8")
    return cues


def _selftest() -> int:
    ep = {
        "id": "_stage_selftest",
        "title_on_screen": "Stage Test",
        "lines": [
            {"who": "leela", "text": "Hello. Today we compare.", "scene": 1},
            {"who": "gobika", "text": "This plate has more.", "scene": 2},
            {"who": "gokul", "text": "They are the same.", "scene": 3},
        ],
    }
    work = Path("/tmp/gogo-stage-selftest")
    out = work / "stage.mp4"
    assemble_stage(ep, out, work, speak=False)
    dur = _probe(out)
    print(f"stage selftest {out} {dur:.2f}s")
    if dur < 2 or not out.is_file():
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Render a cinematic GoGo stage Short without a browser.")
    p.add_argument("--selftest", action="store_true")
    args = p.parse_args(argv)
    if args.selftest:
        return _selftest()
    p.error("pass --selftest, or call assemble_stage from pipeline.daily3d")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
