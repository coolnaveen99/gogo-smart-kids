"""3D classroom with mouth shapes locked to the spoken audio.

Rhubarb reads the waveform and picks a mouth shape at each moment.
The speaker swaps to that shape. Everyone else stays on the closed mouth.
If Rhubarb is not installed, the word timings from the voice still drive the mouth.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import urllib.request
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from pipeline.config import FONT_BOLD, ROOT
from pipeline.scriptread import Word
from pipeline.stage3d import H as TALL_H
from pipeline.stage3d import W as TALL_W
from pipeline.stage3d import build_read

ASSET = ROOT / "assets" / "3d"
FPS = 12
RHUBARB_URL = (
    "https://github.com/DanielSWolf/rhubarb-lip-sync/releases/download/"
    "v1.14.0/Rhubarb-Lip-Sync-1.14.0-Linux.zip"
)
SHAPE = {
    "X": "rest", "A": "rest", "B": "ah", "C": "ah",
    "D": "ee", "E": "ee", "F": "oh", "G": "ee", "H": "ah",
}
VISEME = {"ah": "ah", "ee": "ee", "oh": "oh", "mm": "rest", "ff": "rest", "rest": "rest"}


def _run(cmd: list[str]) -> None:
    subprocess.check_call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def rhubarb_bin() -> Path | None:
    env = os.environ.get("RHUBARB_BINARY", "").strip()
    candidates = [Path(env)] if env else []
    candidates += [
        Path("/opt/rhubarb/rhubarb"),
        ROOT / ".cache" / "rhubarb" / "rhubarb",
        Path("/usr/local/bin/rhubarb"),
    ]
    for path in candidates:
        if path.is_file():
            return path
    dest = ROOT / ".cache" / "rhubarb"
    if os.environ.get("RHUBARB_SKIP_DOWNLOAD") == "1":
        return None
    try:
        dest.mkdir(parents=True, exist_ok=True)
        pack = dest / "rhubarb.zip"
        urllib.request.urlretrieve(RHUBARB_URL, pack)
        with zipfile.ZipFile(pack) as zf:
            zf.extractall(dest)
        for found in dest.rglob("rhubarb"):
            if found.is_file() and os.access(found, os.X_OK) or found.is_file():
                found.chmod(0o755)
                return found
    except Exception:
        return None
    return None


def mouth_track(wav: Path, transcript: str) -> list[dict]:
    """Absolute-free cues: start/end in seconds of this wav, shape rest|ah|ee|oh."""
    binary = rhubarb_bin()
    if binary is not None:
        dialog = wav.with_suffix(".dialog.txt")
        out = wav.with_suffix(".rhubarb.json")
        dialog.write_text(transcript.strip() + "\n", encoding="utf-8")
        proc = subprocess.run(
            [str(binary), "-f", "json", "-d", str(dialog), "-o", str(out), str(wav)],
            capture_output=True, text=True,
        )
        if proc.returncode == 0 and out.is_file():
            data = json.loads(out.read_text(encoding="utf-8"))
            cues = []
            for cue in data.get("mouthCues") or []:
                cues.append({
                    "start": float(cue["start"]),
                    "end": float(cue["end"]),
                    "shape": SHAPE.get(str(cue["value"]), "rest"),
                })
            if cues:
                return cues
    return []


def mouths_from_words(cues: list[dict]) -> list[dict]:
    track = []
    for cue in cues:
        for word in cue.get("words") or []:
            track.append({
                "start": float(word["start"]),
                "end": float(word["end"]),
                "shape": VISEME.get(word.get("viseme") or "rest", "rest"),
                "who": cue.get("who") or "leela",
            })
    return track


def shape_at(track: list[dict], now: float, who: str | None) -> str:
    for cue in track:
        if cue["start"] - 0.02 <= now < cue["end"] + 0.02:
            if who is None or cue.get("who") in (None, who):
                return cue["shape"]
    return "rest"


def _edge_flood(cand: np.ndarray) -> np.ndarray:
    """True for candidate pixels that touch the picture edge, 4-connected."""
    reach = np.zeros(cand.shape, dtype=bool)
    reach[0] = cand[0]
    reach[-1] = cand[-1]
    reach[:, 0] |= cand[:, 0]
    reach[:, -1] |= cand[:, -1]
    reach &= cand
    while True:
        nxt = reach.copy()
        nxt[1:] |= reach[:-1]
        nxt[:-1] |= reach[1:]
        nxt[:, 1:] |= reach[:, :-1]
        nxt[:, :-1] |= reach[:, 1:]
        nxt &= cand
        if np.array_equal(nxt, reach):
            return reach
        reach = nxt


def _key_green(im: Image.Image) -> np.ndarray:
    """Drop the chroma backdrop, including pockets between arms, and keep the saree."""
    arr = np.asarray(im.convert("RGB"))
    rgb = arr.astype(np.int16)
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    # Backdrop is bright and almost pure green. Saree greens are darker or warmer.
    screen = (g > 140) & (g > r + 40) & (g > b + 30) & (r < 80) & (b < 80)
    bg = _edge_flood(screen)
    # Armpits and braid gaps can trap the same pure green without touching the edge.
    trapped = (g > 190) & (r < 50) & (b < 50) & (g > r + 80) & ~bg
    bg = bg | trapped
    soft = (g > r + 22) & (g > b + 14) & (g > 80) & (r < 120)
    for _ in range(2):
        fringe = bg.copy()
        fringe[1:] |= bg[:-1]
        fringe[:-1] |= bg[1:]
        fringe[:, 1:] |= bg[:, :-1]
        fringe[:, :-1] |= bg[:, 1:]
        bg = bg | (fringe & soft)
    out = np.zeros(arr.shape[:2] + (4,), np.uint8)
    out[:, :, :3] = arr
    out[:, :, 3] = np.where(bg, 0, 255)
    edge = np.zeros(bg.shape, dtype=bool)
    keep = ~bg
    edge[1:] |= bg[:-1]
    edge[:-1] |= bg[1:]
    edge[:, 1:] |= bg[:, :-1]
    edge[:, :-1] |= bg[:, 1:]
    edge &= keep
    ring = edge.copy()
    for _ in range(3):
        nxt = ring.copy()
        nxt[1:] |= ring[:-1]
        nxt[:-1] |= ring[1:]
        nxt[:, 1:] |= ring[:, :-1]
        nxt[:, :-1] |= ring[:, 1:]
        ring = nxt & keep
    pix = out[:, :, :3].astype(np.int16)
    cap = np.maximum(pix[:, :, 0], pix[:, :, 2])
    greenish = ring & (pix[:, :, 1] > cap + 12)
    pix[:, :, 1] = np.where(greenish, cap, pix[:, :, 1])
    out[:, :, :3] = np.clip(pix, 0, 255).astype(np.uint8)
    return out


_KEYED: dict[tuple[str, str], np.ndarray] = {}


def _asset_name(name: str, shape: str) -> tuple[str, str]:
    name = name if (ASSET / f"{name}_rest.jpg").is_file() else "leela"
    shape = shape if (ASSET / f"{name}_{shape}.jpg").is_file() else "rest"
    return name, shape


def _keyed(name: str, shape: str) -> np.ndarray:
    name, shape = _asset_name(name, shape)
    cached = _KEYED.get((name, shape))
    if cached is not None:
        return cached
    arr = _key_green(Image.open(ASSET / f"{name}_{shape}.jpg"))
    _KEYED[(name, shape)] = arr
    return arr


def _mouth_on_rest(rest: np.ndarray, shaped: np.ndarray) -> np.ndarray:
    """Keep the body locked. Copy only the head pixels that actually moved."""
    if rest.shape != shaped.shape:
        shaped = np.asarray(
            Image.fromarray(shaped).resize((rest.shape[1], rest.shape[0]), Image.Resampling.LANCZOS)
        )
    opaque = (rest[:, :, 3] > 32) & (shaped[:, :, 3] > 32)
    ys, xs = np.where(rest[:, :, 3] > 32)
    if len(ys) == 0:
        return rest
    y0, y1 = int(ys.min()), int(ys.max())
    x0, x1 = int(xs.min()), int(xs.max())
    head_y1 = y0 + max(1, int((y1 - y0) * 0.36))
    x_pad = int((x1 - x0) * 0.18)
    diff = np.abs(rest[:, :, :3].astype(np.int16) - shaped[:, :, :3].astype(np.int16)).max(axis=2)
    mouth = np.zeros(diff.shape, dtype=bool)
    mouth[y0:head_y1, x0 + x_pad:x1 - x_pad + 1] = True
    mouth &= opaque & (diff > 26)
    for _ in range(5):
        grown = mouth.copy()
        grown[1:] |= mouth[:-1]
        grown[:-1] |= mouth[1:]
        grown[:, 1:] |= mouth[:, :-1]
        grown[:, :-1] |= mouth[:, 1:]
        band = np.zeros(diff.shape, dtype=bool)
        band[y0:head_y1, x0 + x_pad:x1 - x_pad + 1] = True
        mouth = grown & band & (rest[:, :, 3] > 16) & (shaped[:, :, 3] > 16)
    alpha = mouth.astype(np.float32)
    for _ in range(2):
        blur = alpha.copy()
        blur[1:] += alpha[:-1]
        blur[:-1] += alpha[1:]
        blur[:, 1:] += alpha[:, :-1]
        blur[:, :-1] += alpha[:, 1:]
        alpha = blur / 5.0
    out = rest.copy()
    a = alpha[:, :, None]
    out[:, :, :3] = np.clip(shaped[:, :, :3] * a + rest[:, :, :3] * (1.0 - a), 0, 255).astype(np.uint8)
    return out


_SPRITE: dict[tuple[str, str, int], np.ndarray] = {}


def _resize_sprite(rgba: np.ndarray, width: int, height: int) -> np.ndarray:
    """Resize with premultiplied alpha so the green screen does not fringe the hair."""
    alpha = rgba[:, :, 3:4].astype(np.float32) / 255.0
    straight = np.clip(rgba[:, :, :3].astype(np.float32) * alpha, 0, 255).astype(np.uint8)
    colour = np.asarray(Image.fromarray(straight).resize((width, height), Image.Resampling.LANCZOS)).astype(np.float32)
    mask = np.asarray(Image.fromarray(rgba[:, :, 3]).resize((width, height), Image.Resampling.LANCZOS))
    out = np.zeros((height, width, 4), np.uint8)
    safe = np.maximum(mask.astype(np.float32) / 255.0, 1e-4)
    rgb = np.clip(colour / safe[:, :, None], 0, 255).astype(np.uint8)
    out[:, :, :3] = np.where(mask[:, :, None] == 0, 0, rgb)
    out[:, :, 3] = mask
    return out


def _sprite(name: str, shape: str, height: int) -> np.ndarray:
    name, shape = _asset_name(name, shape)
    key = (name, shape, height)
    cached = _SPRITE.get(key)
    if cached is not None:
        return cached
    rgba = _keyed(name, "rest")
    if shape != "rest":
        rgba = _mouth_on_rest(rgba, _keyed(name, shape))
    width = max(1, int(rgba.shape[1] * height / rgba.shape[0]))
    arr = _resize_sprite(rgba, width, height)
    _SPRITE[key] = arr
    return arr


def _paste(frame: np.ndarray, sprite: np.ndarray, x: int, y: int) -> None:
    h, w = sprite.shape[:2]
    fh, fw = frame.shape[:2]
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(fw, x + w), min(fh, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    cut = sprite[y0 - y:y1 - y, x0 - x:x1 - x]
    alpha = cut[:, :, 3:4].astype(np.float32) / 255.0
    bg = frame[y0:y1, x0:x1].astype(np.float32)
    frame[y0:y1, x0:x1] = np.clip(cut[:, :, :3] * alpha + bg * (1 - alpha), 0, 255).astype(np.uint8)


def _background(wide: bool) -> np.ndarray:
    size = (1920, 1080) if wide else (TALL_W, TALL_H)
    im = Image.open(ASSET / "classroom.jpg").convert("RGB")
    # Cover the frame, keep the board and floor.
    scale = max(size[0] / im.width, size[1] / im.height)
    resized = im.resize((int(im.width * scale), int(im.height * scale)), Image.Resampling.LANCZOS)
    left = max(0, (resized.width - size[0]) // 2)
    # Wide lessons keep the floor under their feet. Portrait already fills the room.
    if wide:
        top = max(0, resized.height - size[1])
    else:
        top = max(0, (resized.height - size[1]) // 5)
    return np.asarray(resized.crop((left, top, left + size[0], top + size[1])))


def _caption(frame: np.ndarray, words: list[Word], now: float, title: str) -> np.ndarray:
    im = Image.fromarray(frame, "RGB")
    draw = ImageDraw.Draw(im)
    wide = frame.shape[1] > frame.shape[0]
    size = 42 if wide else 52
    font = ImageFont.truetype(str(FONT_BOLD), size) if FONT_BOLD.is_file() else ImageFont.load_default()
    if title and now < 2.2:
        draw.text((frame.shape[1] // 2, 70), title, font=font, fill=(255, 255, 255), anchor="mm")
    if not words:
        return np.asarray(im)
    y = frame.shape[0] - (150 if wide else 280)
    x = 70.0
    limit = frame.shape[1] - 220
    space = draw.textlength(" ", font=font)
    for word in words:
        width = draw.textlength(word.text, font=font)
        if x + width > limit:
            x = 70.0
            y += size + 12
        active = (word.start - 0.05) <= now <= (word.end + 0.06)
        colour = (255, 220, 50) if active else (255, 255, 255)
        draw.text((int(x), int(y)), word.text, font=font, fill=colour)
        x += width + space
    return np.asarray(im)


def render_frame(now: float, speaker: str, shape: str, words: list[Word], title: str, wide: bool) -> np.ndarray:
    frame = _background(wide).copy()
    height = frame.shape[0]
    width = frame.shape[1]
    slots = {
        "gobika": (0.22 if wide else 0.27, int(height * (0.72 if wide else 0.62))),
        "leela": (0.50, int(height * (0.78 if wide else 0.70))),
        "gokul": (0.78 if wide else 0.76, int(height * (0.68 if wide else 0.56))),
    }
    if speaker not in slots:
        speaker = "leela"
    # Fixed order so a new speaker does not pop in front. The mouth is the only change.
    order = ("gobika", "gokul", "leela")
    feet = int(height * (0.92 if wide else 0.80))
    for name in order:
        cx, body = slots[name]
        use = shape if name == speaker else "rest"
        sprite = _sprite(name, use, body)
        x = int(width * cx - sprite.shape[1] / 2)
        y = feet - sprite.shape[0]
        _paste(frame, sprite, x, y)
    shown = words if words else []
    return _caption(frame, shown, now, title if not wide else "")


def assemble_talk(ep: dict, out: Path, work: Path, *, speak: bool = True, wide: bool = False) -> list[dict]:
    if not (ASSET / "classroom.jpg").is_file():
        raise RuntimeError("missing assets/3d classroom")
    cues, voice, duration = build_read(ep, work, speak=speak, fit=not wide)
    transcript = " ".join(c["text"] for c in cues)
    local = mouth_track(voice, transcript)
    source = "rhubarb" if local else "words"
    if local:
        track = [{"start": c["start"], "end": c["end"], "shape": c["shape"], "who": None} for c in local]
    else:
        track = mouths_from_words(cues)
    print(f"lip-sync {source} cues={len(track)} duration={duration:.1f}s", flush=True)
    size = (1920, 1080) if wide else (TALL_W, TALL_H)
    nframes = max(1, int(math.ceil(duration * FPS)))
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{size[0]}x{size[1]}", "-r", str(FPS), "-i", "pipe:0",
        "-i", str(voice),
        "-t", f"{duration:.3f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-ac", "2", "-ar", "48000",
        "-movflags", "+faststart", str(out),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    assert proc.stdin is not None
    title = ep.get("title_on_screen") or ep.get("title") or ""
    try:
        for i in range(nframes):
            now = i / FPS
            cue = None
            for item in cues:
                if item["start"] - 0.05 <= now <= item["end"] + 0.08:
                    cue = item
            speaker = (cue or {}).get("who") or "leela"
            # Rhubarb cues are for the whole mix, so they apply only while someone is talking.
            shape = shape_at(track, now, None if local else speaker) if cue else "rest"
            if not cue:
                shape = "rest"
            words = []
            if cue and now >= cue["start"] - 0.02:
                words = [Word(w["text"], w["start"], w["end"], w.get("viseme") or "rest") for w in cue["words"]]
            frame = render_frame(now, speaker, shape, words, title, wide)
            proc.stdin.write(np.ascontiguousarray(frame).tobytes())
    finally:
        proc.stdin.close()
        code = proc.wait()
    if code != 0 or not out.is_file():
        raise RuntimeError(f"3d encode failed ({code})")
    (work / "cues.json").write_text(json.dumps({"cues": cues, "mouth": track}, indent=2), encoding="utf-8")
    return cues
