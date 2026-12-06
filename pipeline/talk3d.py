"""3D classroom. The cast breathes, shifts weight, and sits on a shadow.

Rhubarb reads the waveform and picks a mouth shape at each moment.
The speaker swaps to that shape. Everyone else stays on the closed mouth.
The room drifts a little, so the shot is not a locked slide.
If Rhubarb is not installed, the word timings from the voice still drive the mouth.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import hashlib
import urllib.request
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from pipeline.config import FONT_BOLD, ROOT
from pipeline.bench import action_panel
from pipeline.scriptcheck import validate_episode, validate_script
from pipeline.lessonscript import lesson_photo, objects_of, precise_lines, prop_label
from pipeline.topicart import (
    collected_credits, credits_paragraph, keyword_for_line, label_for, paint_topic,
    pop_alpha, prefetch_for_lines, reset_credits,
)
from pipeline.scriptread import Word
from pipeline.stage3d import H as TALL_H
from pipeline.stage3d import W as TALL_W
from pipeline.stage3d import build_read

ASSET = ROOT / "assets" / "3d"
FPS = 24
RHUBARB_URL = (
    "https://github.com/DanielSWolf/rhubarb-lip-sync/releases/download/"
    "v1.14.0/Rhubarb-Lip-Sync-1.14.0-Linux.zip"
)
RHUBARB_SHA256 = "a9a9074862cff47b2d59b8bf399a678a3b0b74f9452ad6ad94cb292913dd8667"
SHAPE = {
    "X": "rest", "A": "rest", "B": "ah", "C": "ah",
    "D": "ee", "E": "ee", "F": "oh", "G": "ee", "H": "ah",
}
VISEME = {"ah": "ah", "ee": "ee", "oh": "oh", "mm": "rest", "ff": "rest", "rest": "rest"}


def _run(cmd: list[str]) -> None:
    subprocess.check_call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _safe_members(zf: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    members = []
    for info in zf.infolist():
        parts = Path(info.filename).parts
        if not info.filename or info.filename.startswith("/") or ".." in parts:
            raise RuntimeError(f"refusing archive path {info.filename}")
        members.append(info)
    return members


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
        digest = hashlib.sha256(pack.read_bytes()).hexdigest()
        if digest != RHUBARB_SHA256:
            pack.unlink(missing_ok=True)
            raise RuntimeError("rhubarb download failed the checksum")
        with zipfile.ZipFile(pack) as zf:
            zf.extractall(dest, members=_safe_members(zf))
        for found in dest.rglob("rhubarb"):
            if found.is_file() and os.access(found, os.X_OK) or found.is_file():
                found.chmod(0o755)
                return found
    except Exception as exc:
        print(f"lip-sync download failed: {exc}", flush=True)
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


# How far each mouth drawing may open. Full strength looks like a stuck shout.
_OPEN_CAP = {"ah": 0.70, "ee": 0.56, "oh": 0.62, "rest": 0.0}


def blend_open(track: list[dict], now: float, loud: float) -> tuple[str, float]:
    """Crossfade into the current mouth, and never slam it fully open.

    Rhubarb and word timings pick the shape. The amount eases in over about
    50ms and follows how loud that moment is, the same idea as a blend-shape
    weight. A closed M, B, or P stays shut.
    """
    best = None
    best_w = 0.0
    for cue in track:
        start = float(cue["start"]) - 0.03
        end = float(cue["end"]) + 0.03
        if now < start or now >= end:
            continue
        edge = min(now - start, end - now)
        weight = min(1.0, edge / 0.05)
        weight = weight * weight * (3.0 - 2.0 * weight)
        if weight >= best_w:
            best_w = weight
            best = cue
    if best is None or best_w <= 0.0:
        return "rest", 0.0
    shape = best.get("shape") or "rest"
    cap = _OPEN_CAP.get(shape, 0.55)
    if cap <= 0.0:
        return "rest", 0.0
    loud = max(0.0, min(1.0, float(loud)))
    return shape, cap * best_w * (0.40 + 0.60 * loud)


def loudness_track(wav: Path, nframes: int) -> list[float]:
    """0 to 1 loudness for each video frame. Silence stays 0."""
    import wave

    try:
        with wave.open(str(wav)) as handle:
            channels = handle.getnchannels()
            width = handle.getsampwidth()
            rate = handle.getframerate()
            raw = handle.readframes(handle.getnframes())
    except (wave.Error, OSError, EOFError):
        return [0.55] * nframes
    if width != 2 or not raw:
        return [0.55] * nframes
    samples = np.frombuffer(raw, dtype="<i2").astype(np.float32)
    if channels > 1:
        samples = samples[: len(samples) // channels * channels].reshape(-1, channels).mean(axis=1)
    hop = max(1, int(rate / FPS))
    vals = []
    for i in range(nframes):
        window = samples[i * hop:(i + 1) * hop]
        vals.append(0.0 if window.size == 0 else float(np.sqrt(np.mean(window * window)) / 32768.0))
    arr = np.asarray(vals, np.float32)
    peak = float(np.percentile(arr, 92)) if arr.size else 0.0
    if peak < 1e-4:
        return [0.0] * nframes
    return [max(0.0, min(1.0, float(v / peak))) for v in arr]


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


def _lips_only(rest: np.ndarray, shaped: np.ndarray) -> np.ndarray:
    """Replace the whole mouth, not a second mouth painted over the smile.

    Eyes stay on the rest drawing. The box is wide enough to hide the closed
    lips, otherwise both mouths show at once.
    """
    if rest.shape != shaped.shape:
        shaped = np.asarray(
            Image.fromarray(shaped).resize((rest.shape[1], rest.shape[0]), Image.Resampling.LANCZOS)
        )
    ys, xs = np.where(rest[:, :, 3] > 32)
    out = np.zeros_like(rest)
    if len(ys) == 0:
        return out
    y0, y1 = int(ys.min()), int(ys.max())
    x0, x1 = int(xs.min()), int(xs.max())
    body = max(1, y1 - y0)
    top = y0 + int(body * 0.125)
    bot = y0 + int(body * 0.32)
    pad = int((x1 - x0) * 0.24)
    mouth = np.zeros(rest.shape[:2], dtype=bool)
    mouth[top:bot, x0 + pad:x1 - pad + 1] = True
    mouth &= (rest[:, :, 3] > 16) & (shaped[:, :, 3] > 16)
    alpha = mouth.astype(np.float32)
    for _ in range(3):
        blur = alpha.copy()
        blur[1:] += alpha[:-1]
        blur[:-1] += alpha[1:]
        blur[:, 1:] += alpha[:, :-1]
        blur[:, :-1] += alpha[:, 1:]
        alpha = blur / 5.0
    alpha[: y0 + int(body * 0.12)] = 0
    out[:, :, :3] = shaped[:, :, :3]
    out[:, :, 3] = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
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
    arr = _grade_sprite(_resize_sprite(rgba, width, height))
    _SPRITE[key] = arr
    return arr


_LIPS: dict[tuple[str, str, int], np.ndarray] = {}


def _lip_sprite(name: str, shape: str, height: int) -> np.ndarray:
    name, shape = _asset_name(name, shape if shape != "rest" else "ah")
    key = (name, shape, height)
    cached = _LIPS.get(key)
    if cached is not None:
        return cached
    layer = _lips_only(_keyed(name, "rest"), _keyed(name, shape))
    width = max(1, int(layer.shape[1] * height / max(1, layer.shape[0])))
    arr = _grade_sprite(_resize_sprite(layer, width, height))
    _LIPS[key] = arr
    return arr


def _grade_sprite(arr: np.ndarray) -> np.ndarray:
    """Warm the cutout toward the classroom light and soften the edge."""
    rgb = arr[:, :, :3].astype(np.float32)
    rgb[:, :, 0] = np.clip(rgb[:, :, 0] * 1.03 + 3, 0, 255)
    rgb[:, :, 1] = np.clip(rgb[:, :, 1] * 1.01 + 1, 0, 255)
    rgb[:, :, 2] = np.clip(rgb[:, :, 2] * 0.96, 0, 255)
    alpha = Image.fromarray(arr[:, :, 3]).filter(ImageFilter.GaussianBlur(radius=0.7))
    out = np.empty_like(arr)
    out[:, :, :3] = rgb.astype(np.uint8)
    out[:, :, 3] = np.asarray(alpha)
    return out


def _cover_mouth(base: np.ndarray, lip: np.ndarray) -> np.ndarray:

    """Put one mouth on the face. A half-transparent mouth leaves the smile showing underneath."""
    out = base.copy()
    alpha = lip[:, :, 3:4].astype(np.float32) / 255.0
    out[:, :, :3] = np.clip(lip[:, :, :3].astype(np.float32) * alpha + base[:, :, :3].astype(np.float32) * (1.0 - alpha), 0, 255).astype(np.uint8)
    return out


def _pose(now: float, name: str, speaker: str) -> tuple[int, int, float]:
    """A slow breath. A fast bounce is what makes a cutout look generated."""
    phase = {"gobika": 0.2, "leela": 1.7, "gokul": 2.8}.get(name, 0.0)
    energy = 1.0 if name == speaker else 0.35
    # Keep dy at 0 so a breath never lifts the shoes off the floor.
    # The scale change grows the sprite upward from the foot anchor.
    dy = 0
    dx = int(math.sin(now * 0.37 + phase) * 2)
    scale = 1.0 + 0.008 * math.sin(now * 1.15 + phase) * energy
    return dx, dy, scale


def _posed(sprite: np.ndarray, scale: float) -> np.ndarray:
    if abs(scale - 1.0) < 0.004:
        return sprite
    height, width = sprite.shape[:2]
    next_h = max(1, int(height * scale))
    next_w = max(1, int(width * (2.0 - scale)))
    image = Image.fromarray(sprite, "RGBA").resize((next_w, next_h), Image.Resampling.BILINEAR)
    return np.asarray(image)


def _shadow(frame: np.ndarray, x: int, y: int, wide: int) -> None:
    """A soft, blurred contact shadow painted on a small patch only."""
    rx = max(18, int(wide))
    ry = max(8, int(rx * 0.30))
    pad = 18
    w, h = rx * 2 + pad * 2, ry * 2 + pad * 2
    shade = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(shade).ellipse((pad, pad, w - pad, h - pad), fill=(42, 28, 16, 88))
    shade = shade.filter(ImageFilter.GaussianBlur(radius=7))
    fx, fy = x - w // 2, y - h // 2
    fh, fw = frame.shape[:2]
    x0, y0 = max(0, fx), max(0, fy)
    x1, y1 = min(fw, fx + w), min(fh, fy + h)
    if x1 <= x0 or y1 <= y0:
        return
    cut = np.asarray(shade)[y0 - fy:y1 - fy, x0 - fx:x1 - fx]
    alpha = cut[:, :, 3:4].astype(np.float32) / 255.0
    bg = frame[y0:y1, x0:x1].astype(np.float32)
    frame[y0:y1, x0:x1] = np.clip(cut[:, :, :3] * alpha + bg * (1.0 - alpha), 0, 255).astype(np.uint8)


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


def _portrait_classroom_slice(im: Image.Image) -> tuple[int, int]:
    """The same vertical window the Short uses: almost the whole room."""
    scale = max(TALL_W / im.width, TALL_H / im.height) * 1.28
    slack = max(0.0, im.height * scale - TALL_H)
    y0 = int(round((slack * 0.18) / scale))
    y1 = min(im.height, y0 + int(round(TALL_H / scale)))
    return max(0, y0), max(y0 + 1, y1)


def _extend_to_wide(sharp: Image.Image, width: int, x0: int) -> Image.Image:
    """Fill 16:9 by stretching the left and right edges, then keep the room sharp.

    The floor band is stretched with only a light blur so feet have wood to stand on.
    """
    height = sharp.height
    canvas = Image.new("RGB", (width, height))
    strip = 80
    left = sharp.crop((0, 0, strip, height)).resize((x0 + strip, height), Image.Resampling.LANCZOS)
    canvas.paste(left.filter(ImageFilter.GaussianBlur(radius=10)), (0, 0))
    right_gap = width - (x0 + sharp.width)
    right = sharp.crop((sharp.width - strip, 0, sharp.width, height)).resize(
        (right_gap + strip, height), Image.Resampling.LANCZOS
    )
    canvas.paste(right.filter(ImageFilter.GaussianBlur(radius=10)), (x0 + sharp.width - strip, 0))
    floor_y = int(height * 0.68)
    floor_h = height - floor_y
    floor_strip = min(180, sharp.width // 2)
    left_floor = sharp.crop((0, floor_y, floor_strip, height)).resize(
        (x0 + floor_strip, floor_h), Image.Resampling.LANCZOS
    )
    canvas.paste(left_floor.filter(ImageFilter.GaussianBlur(radius=2)), (0, floor_y))
    right_floor = sharp.crop((sharp.width - floor_strip, floor_y, sharp.width, height)).resize(
        (right_gap + floor_strip, floor_h), Image.Resampling.LANCZOS
    )
    canvas.paste(right_floor.filter(ImageFilter.GaussianBlur(radius=2)), (x0 + sharp.width - floor_strip, floor_y))
    canvas.paste(sharp, (x0, 0))
    return canvas


def _wide_classroom(im: Image.Image, now: float) -> Image.Image:
    """Show the full classroom in 16:9. A cover crop of this tall photo is only floor."""
    size_w, size_h = 1920, 1080
    y0, y1 = _portrait_classroom_slice(im)
    sharp = im.crop((0, y0, im.width, y1)).resize(
        (max(1, int(im.width * size_h / max(1, y1 - y0))), size_h),
        Image.Resampling.LANCZOS,
    )
    x0 = (size_w - sharp.width) // 2
    drift = int(math.sin(now * 0.22) * 12)
    x0 = max(0, min(size_w - sharp.width, x0 + drift))
    return _extend_to_wide(sharp, size_w, x0)


def _background(wide: bool, now: float = 0.0) -> np.ndarray:
    size = (1920, 1080) if wide else (TALL_W, TALL_H)
    im = Image.open(ASSET / "classroom.jpg").convert("RGB")
    if wide:
        resized = _wide_classroom(im, now)
        frame = np.asarray(resized).astype(np.float32)
    else:
        # Portrait is scaled in so the children sit in the room, not in empty foreground floor.
        scale = max(size[0] / im.width, size[1] / im.height) * 1.28
        resized = im.resize((int(im.width * scale), int(im.height * scale)), Image.Resampling.LANCZOS)
        left = max(0, (resized.width - size[0]) // 2)
        slack = max(0, resized.height - size[1])
        # 0.18 trims a little ceiling and a lot of near-camera floor.
        top = max(0, int(slack * 0.18))
        drift = int(math.sin(now * 0.22) * 12)
        left = max(0, min(resized.width - size[0], left + drift))
        frame = np.asarray(resized.crop((left, top, left + size[0], top + size[1]))).astype(np.float32)
    height, width = frame.shape[:2]
    yy = np.linspace(0.94, 1.0, height, dtype=np.float32)[:, None]
    xx = np.linspace(1.03, 0.96, width, dtype=np.float32)[None, :]
    frame *= (yy * xx)[:, :, None]
    return np.clip(frame, 0, 255).astype(np.uint8)


def _caption(frame: np.ndarray, words: list[Word], now: float, title: str) -> np.ndarray:
    """Three words on a dark rounded plate in the safe band. The spoken word is yellow.

    YouTube Shorts covers the top 15% and the bottom 25%. A full sentence
    down there is hidden, and a title card hides the experiment. The title
    stays on the YouTube page, not on the picture.
    """
    del title
    if not words:
        return frame
    wide = frame.shape[1] > frame.shape[0]
    size = 48 if wide else 62
    font = ImageFont.truetype(str(FONT_BOLD), size) if FONT_BOLD.is_file() else ImageFont.load_default()
    active_i = 0
    for index, word in enumerate(words):
        if (word.start - 0.05) <= now <= (word.end + 0.06):
            active_i = index
            break
    else:
        active_i = 0 if now < words[0].start else len(words) - 1
    start = max(0, min(active_i - 1, len(words) - 3))
    chunk = words[start:start + 3]
    probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    widths = [probe.textlength(word.text, font=font) for word in chunk]
    space = probe.textlength(" ", font=font)
    total = sum(widths) + space * max(0, len(chunk) - 1)
    pad_x, pad_y = 28, 14
    y = int(frame.shape[0] * (0.82 if wide else 0.69))
    x0 = int((frame.shape[1] - total) / 2)
    plate = Image.new("RGBA", (frame.shape[1], frame.shape[0]), (0, 0, 0, 0))
    draw = ImageDraw.Draw(plate)
    box = (x0 - pad_x, y - pad_y, int(x0 + total + pad_x), y + size + pad_y)
    draw.rounded_rectangle(box, radius=18, fill=(10, 12, 18, 210))
    x = float(x0)
    for word, width in zip(chunk, widths):
        active = (word.start - 0.05) <= now <= (word.end + 0.06)
        fill = (255, 214, 64) if active else (255, 255, 255)
        draw.text((int(x), y), word.text, font=font, fill=fill)
        x += width + space
    base = Image.fromarray(frame, "RGB").convert("RGBA")
    return np.asarray(Image.alpha_composite(base, plate).convert("RGB"))


def _cover(im: Image.Image, size: tuple[int, int]) -> Image.Image:
    scale = max(size[0] / im.width, size[1] / im.height)
    resized = im.resize((max(size[0], int(im.width * scale)), max(size[1], int(im.height * scale))), Image.Resampling.LANCZOS)
    left = max(0, (resized.width - size[0]) // 2)
    top = max(0, (resized.height - size[1]) // 2)
    return resized.crop((left, top, left + size[0], top + size[1]))


def _paint_prop(frame: np.ndarray, prop: Path, label: str, wide: bool) -> np.ndarray:
    """The lesson photo sits above the cast (or beside them in a wide video)."""
    im = Image.fromarray(frame, "RGB")
    photo = Image.open(prop).convert("RGB")
    height, width = frame.shape[:2]
    if wide:
        box = (0, 0, int(width * 0.46), height)
    else:
        box = (0, 0, width, int(height * 0.36))
    im.paste(_cover(photo, (box[2] - box[0], box[3] - box[1])), (box[0], box[1]))
    if label:
        draw = ImageDraw.Draw(im)
        size = 36 if wide else 40
        font = ImageFont.truetype(str(FONT_BOLD), size) if FONT_BOLD.is_file() else ImageFont.load_default()
        text = label if len(label) < 72 else label[:69] + "..."
        y = box[3] - (70 if not wide else 64)
        draw.rounded_rectangle((28, y - 8, min(width - 28, 28 + int(draw.textlength(text, font=font)) + 36), y + size + 16), 16, fill=(20, 24, 28))
        draw.text((46, y), text, font=font, fill=(255, 255, 255))
    return np.array(im)


def _held_lesson(frame: np.ndarray, episode_id: str, objects: list[str], step: int) -> None:
    """The object sits in the teacher's hands, not on a chart above the children."""
    if not objects:
        return
    height, width = frame.shape[:2]
    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    pen = ImageDraw.Draw(layer)
    cx, cy = width // 2, int(height * 0.50)
    if episode_id == "shapes_all_around_us":
        if step in (3,):
            pen.rounded_rectangle((cx - 110, cy - 110, cx + 110, cy + 110), 12, fill=(236, 236, 240, 255), outline=(32, 36, 42, 255), width=8)
        elif step == 4:
            pen.polygon([(cx, cy - 130), (cx - 130, cy + 100), (cx + 130, cy + 100)], fill=(240, 186, 40, 255), outline=(32, 36, 42, 255))
        elif step == 5:
            pen.rounded_rectangle((cx - 150, cy - 90, cx + 150, cy + 110), 10, fill=(186, 140, 84, 255), outline=(32, 36, 42, 255), width=8)
        else:
            pen.ellipse((cx - 230, cy - 80, cx - 70, cy + 80), fill=(248, 248, 246, 255), outline=(32, 36, 42, 255), width=8)
            pen.line((cx - 150, cy - 55, cx - 150, cy + 55), fill=(32, 36, 42, 255), width=4)
            pen.line((cx - 205, cy, cx - 95, cy), fill=(32, 36, 42, 255), width=4)
            pen.rounded_rectangle((cx + 20, cy - 90, cx + 190, cy + 90), 14, fill=(36, 64, 140, 255), outline=(16, 20, 32, 255), width=6)
            pen.ellipse((cx + 70, cy - 40, cx + 145, cy + 36), fill=(255, 236, 170, 255), outline=(32, 36, 42, 255), width=4)
    else:
        card = action_panel(episode_id, objects, step, 0.8, (460, 340))
        layer.paste(card.convert("RGBA"), (cx - 230, cy - 40))
    frame[:] = np.array(Image.alpha_composite(Image.fromarray(frame, "RGB").convert("RGBA"), layer).convert("RGB"))


def _hand_balloon(frame: np.ndarray, x: int, y: int) -> None:
    """The child holds the balloon that the lesson is flying."""
    tool = Image.new("RGBA", (frame.shape[1], frame.shape[0]), (0, 0, 0, 0))
    pen = ImageDraw.Draw(tool)
    pen.ellipse((x - 28, y - 78, x + 28, y - 16), fill=(214, 48, 46, 255), outline=(32, 36, 42, 255))
    pen.line((x, y - 16, x, y + 24), fill=(70, 74, 82, 255), width=3)
    frame[:] = np.array(Image.alpha_composite(Image.fromarray(frame, "RGB").convert("RGBA"), tool).convert("RGB"))


def _hand_tool(frame: np.ndarray, x: int, y: int, step: int, colour_mix: bool) -> None:
    """A bottle in the child's hand, so the pour belongs to them."""
    if step <= 0:
        return
    colour = (36, 104, 230) if colour_mix and step <= 2 else (245, 196, 24) if colour_mix else (36, 104, 230)
    tool = Image.new("RGBA", (frame.shape[1], frame.shape[0]), (0, 0, 0, 0))
    pen = ImageDraw.Draw(tool)
    pen.rounded_rectangle((x - 22, y - 70, x + 22, y + 8), 8, fill=colour + (255,))
    pen.rectangle((x - 8, y - 92, x + 8, y - 64), fill=(240, 240, 236, 255))
    if step in (2, 4):
        pen.polygon([(x + 10, y - 40), (x + 70, y + 30), (x + 18, y - 20)], fill=colour + (230,))
    frame[:] = np.array(Image.alpha_composite(Image.fromarray(frame, "RGB").convert("RGBA"), tool).convert("RGB"))


def _visible_frac(name: str) -> float:
    """How much of the sprite canvas is actually the character, not padding."""
    arr = _keyed(name, "rest")
    ys = np.where(arr[:, :, 3] > 16)[0]
    if len(ys) == 0:
        return 1.0
    return (int(ys.max()) - int(ys.min()) + 1) / arr.shape[0]


def _visible_sole(sprite: np.ndarray) -> int:
    """Row of the lowest visible pixel, used so feet sit on the floor mark."""
    ys = np.where(sprite[:, :, 3] > 16)[0]
    if len(ys) == 0:
        return max(0, sprite.shape[0] - 1)
    return int(ys.max())


def _body_for_visible(name: str, visible: int) -> int:
    return max(1, int(round(visible / max(_visible_frac(name), 0.2))))


def _cast_layout(speaker: str, wide: bool, height: int) -> tuple[dict, dict]:
    """Close-up on the speaker. The other two stay further back on the floor."""
    others = [name for name in ("gokul", "gobika", "leela") if name != speaker]
    if wide:
        # Visible height, not canvas height: the cutouts have transparent padding.
        slots = {
            speaker: (0.50, _body_for_visible(speaker, int(height * 0.70))),
            others[0]: (0.16, _body_for_visible(others[0], int(height * 0.55))),
            others[1]: (0.85, _body_for_visible(others[1], int(height * 0.55))),
        }
        feet = {
            speaker: int(height * 0.965),
            others[0]: int(height * 0.95),
            others[1]: int(height * 0.95),
        }
    else:
        # Side characters used to be parked at ~65% of the frame, which is
        # the wall and shelves. The wooden floor starts below that line.
        # Keep them a little higher than the speaker for depth, but clearly
        # on the floor, and small enough that heads stay under the topic card.
        slots = {
            speaker: (0.50, _body_for_visible(speaker, int(height * 0.72))),
            others[0]: (0.22, _body_for_visible(others[0], int(height * 0.50))),
            others[1]: (0.78, _body_for_visible(others[1], int(height * 0.50))),
        }
        feet = {
            speaker: int(height * 0.97),
            others[0]: int(height * 0.93),
            others[1]: int(height * 0.93),
        }
    return slots, feet


def _mix_layout(a: dict, b: dict, t: float) -> dict:
    out = {}
    for name in b:
        ax, ay = a[name]
        bx, by = b[name]
        out[name] = (ax + (bx - ax) * t, int(ay + (by - ay) * t))
    return out


def _mix_feet(a: dict, b: dict, t: float) -> dict:
    return {name: int(a[name] + (b[name] - a[name]) * t) for name in b}


def render_frame(
    now: float,
    speaker: str,
    shape: str,
    words: list[Word],
    title: str,
    wide: bool,
    open_amount: float | None = None,
    prop: Path | None = None,
    prop_label: str = "",
    act: int = 0,
    act_t: float = 0.0,
    episode_id: str = "",
    objects: list[str] | None = None,
    from_speaker: str | None = None,
    switch_t: float = 1.0,
    topic_image: Path | None = None,
    topic_label: str = "",
    topic_alpha: float = 1.0,
    topic_scale: float = 1.0,
) -> np.ndarray:
    frame = _background(wide, now).copy()
    objects = list(objects or [])
    height = frame.shape[0]
    width = frame.shape[1]
    # Close-up on whoever is speaking, the way a 3D Short cuts to the tomato.
    # The other two stay in the room, smaller and further back.
    if speaker not in ("gobika", "gokul", "leela"):
        speaker = "leela"
    prev = from_speaker if from_speaker in ("gobika", "gokul", "leela") else speaker
    t = max(0.0, min(1.0, switch_t))
    t = t * t * (3.0 - 2.0 * t)
    slots_to, feet_to = _cast_layout(speaker, wide, height)
    if prev != speaker and t < 0.999:
        slots_from, feet_from = _cast_layout(prev, wide, height)
        slots = _mix_layout(slots_from, slots_to, t)
        feet = _mix_feet(feet_from, feet_to, t)
    else:
        slots, feet = slots_to, feet_to
    others = [name for name in ("gokul", "gobika", "leela") if name != speaker]
    amount = 0.0 if shape == "rest" else (0.62 if open_amount is None else max(0.0, min(0.75, open_amount)))
    order = others + [speaker]
    hand = None
    for name in order:
        cx, body = slots[name]
        dx, dy, scale = _pose(now, name, speaker)
        sprite = _posed(_sprite(name, "rest", int(body)), scale)
        if name == speaker and amount > 0.04 and shape != "rest":
            lip = _posed(_lip_sprite(name, shape, int(body)), scale)
            if lip.shape[:2] != sprite.shape[:2]:
                lip = np.asarray(Image.fromarray(lip, "RGBA").resize((sprite.shape[1], sprite.shape[0]), Image.Resampling.BILINEAR))
            sprite = _cover_mouth(sprite, lip)
        x = int(width * cx - sprite.shape[1] / 2) + dx
        # Plant the visible sole on the floor mark, ignoring transparent padding.
        sole = _visible_sole(sprite)
        y = feet[name] - sole
        _shadow(frame, int(width * cx) + dx, min(height - 12, feet[name] - 2), int(sprite.shape[1] * 0.24))
        _paste(frame, sprite, x, y)
        if name == speaker:
            hand = (int(width * cx) + dx, int(y + sprite.shape[0] * 0.55))
    if objects:
        _held_lesson(frame, episode_id, objects, act)
    if hand and objects and act > 0:
        blob = " ".join(objects).lower()
        if "rocket" in episode_id and act <= 5:
            _hand_balloon(frame, hand[0], hand[1])
        elif "paint" in blob:
            _hand_tool(frame, hand[0], hand[1], act, True)
    if topic_image is not None and topic_alpha > 0.02:
        frame = paint_topic(
            frame, topic_image, wide=wide, label=topic_label,
            alpha=topic_alpha, scale=topic_scale,
        )
    return _caption(frame, words if words else [], now, title if not wide else "")


def render_frame_teen(
    now: float,
    speaker: str,
    shape: str,
    words: list[Word],
    title: str,
    wide: bool,
    open_amount: float | None,
    theme: str,
    scene: int,
    points: list[tuple[str, float]],
) -> np.ndarray:
    """Ages 9-15 look: topic background with camera motion, big cast, key-point board."""
    from pipeline import look

    frame = look.camera(theme, wide, now, scene)
    frame = look.board(frame, title, points, now, theme, wide)
    height, width = frame.shape[:2]
    if speaker not in ("gobika", "gokul", "leela"):
        speaker = "leela"
    amount = 0.0 if shape == "rest" else (0.62 if open_amount is None else max(0.0, min(0.75, open_amount)))
    for i, (name, cx, top, body) in enumerate(look.slots(wide, height, width, speaker)):
        sprite = _sprite(name, "rest", body)
        talking = name == speaker
        if talking and amount > 0.04 and shape != "rest":
            sprite = _cover_mouth(sprite, _lip_sprite(name, shape, body))
        # Idle breathing for everyone, a livelier bob and sway for the speaker.
        bob = math.sin(now * 2.2 + i * 1.7) * (14 if talking else 6)
        sway = math.sin(now * 1.3 + i) * (10 if talking else 4)
        if talking:
            bob -= abs(math.sin(now * 5.0)) * 10 * min(1.0, amount * 2)
        x = int(cx - sprite.shape[1] / 2 + sway)
        y = int(top + bob)
        _paste(frame, sprite, x, y)
    # Use the existing classroom caption style; do not change _caption.
    return _caption(frame, words if words else [], now, title if not wide else "")


def write_storyboard(ep: dict, dest: Path) -> Path:
    """One still for each step, so the lesson can be checked before the full render."""
    objs = objects_of(ep)
    title = ep.get("title_on_screen") or ep.get("title") or ""
    acts = (0, 1, 2, 4) if objs else (0,)
    tiles = []
    for act in acts:
        frame = render_frame(
            0.3, "gobika" if act else "leela", "rest", [], title, False,
            act=act, act_t=0.85, episode_id=str(ep.get("id") or ""), objects=objs,
        )
        tiles.append(Image.fromarray(frame).resize((270, 480), Image.Resampling.LANCZOS))
    sheet = Image.new("RGB", (270 * len(tiles), 480))
    for index, tile in enumerate(tiles):
        sheet.paste(tile, (270 * index, 0))
    dest.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(dest, quality=80)
    return dest


def assemble_talk(ep: dict, out: Path, work: Path, *, speak: bool = True, wide: bool = False) -> list[dict]:
    if not (ASSET / "classroom.jpg").is_file():
        raise RuntimeError("missing assets/3d classroom")
    ep = dict(ep)
    validate_episode(ep)
    if ep.get("scenes"):
        ep["lines"] = precise_lines(ep)
    # Short rules apply to English Shorts only. Language versions were already
    # checked in English, then translated.
    if not ep.get("lang"):
        validate_script(ep, short=not wide)
    write_storyboard(ep, work / "storyboard.jpg")
    cues, voice, duration = build_read(ep, work, speak=speak, fit=not wide)
    # Rhubarb's viseme model is English. Language audio uses word timings + loudness.
    local = []
    if not ep.get("lang"):
        transcript = " ".join(c.get("spoken") or c["text"] for c in cues)
        local = mouth_track(voice, transcript)
    source = "rhubarb" if local else "words"
    if local:
        track = [{"start": c["start"], "end": c["end"], "shape": c["shape"], "who": None} for c in local]
    else:
        track = mouths_from_words(cues)
    print(f"lip-sync {source} cues={len(track)} duration={duration:.1f}s", flush=True)
    size = (1920, 1080) if wide else (TALL_W, TALL_H)
    nframes = max(1, int(math.ceil(duration * FPS)))
    levels = loudness_track(voice, nframes)
    photo = lesson_photo(str(ep.get("id") or ""))
    objects = objects_of(ep)
    reset_credits()
    topic_paths = prefetch_for_lines(
        list(ep.get("lines") or []),
        theme=str(ep.get("theme") or ""),
        title=str(ep.get("title") or ep.get("title_on_screen") or ""),
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{size[0]}x{size[1]}", "-r", str(FPS), "-i", "pipe:0",
        "-i", str(voice),
        "-t", f"{duration:.3f}",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-profile:v", "high", "-pix_fmt", "yuv420p",
        "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
        "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-ar", "48000",
        "-movflags", "+faststart", str(out),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    assert proc.stdin is not None
    title = ep.get("title_on_screen") or ep.get("title") or ""
    from_speaker = None
    to_speaker = None
    switch_at = 0.0
    topic_slug = None
    topic_started = 0.0
    try:
        for i in range(nframes):
            now = i / FPS
            cue = None
            for item in cues:
                if item["start"] - 0.05 <= now <= item["end"] + 0.08:
                    cue = item
            speaker = (cue or {}).get("who") or "leela"
            if to_speaker is None:
                to_speaker = speaker
                from_speaker = speaker
            elif speaker != to_speaker:
                from_speaker = to_speaker
                to_speaker = speaker
                switch_at = now
            switch_t = min(1.0, (now - switch_at) / 0.40)
            if cue:
                shape, amount = blend_open(track, now, levels[i] if i < len(levels) else 0.5)
            else:
                shape, amount = "rest", 0.0
            words = []
            if cue and now >= cue["start"] - 0.02:
                words = [Word(w["text"], w["start"], w["end"], w.get("viseme") or "rest") for w in cue["words"]]
            scene = int((cue or {}).get("scene") or 1)
            act = int((cue or {}).get("act") or 0)
            span = max(0.2, float((cue or {}).get("end") or 1) - float((cue or {}).get("start") or 0))
            act_t = 0.0 if cue is None else max(0.0, min(1.0, (now - float(cue["start"])) / span))
            label = prop_label(ep, scene) if photo else ""
            slug = keyword_for_line(
                cue or {}, previous=topic_slug,
                theme=str(ep.get("theme") or ""),
                title=title,
            )
            if slug and slug != topic_slug:
                topic_slug = slug
                topic_started = now if i else -1.0  # first frame already visible
            t_alpha, t_scale = pop_alpha(now, topic_started) if topic_slug else (0.0, 1.0)
            if i == 0 and topic_slug:
                t_alpha, t_scale = 1.0, 1.0
            topic_path = topic_paths.get(topic_slug or "")
            frame = render_frame(
                now, speaker, shape, words, title, wide,
                open_amount=amount, prop=photo, prop_label=label,
                act=act, act_t=act_t, episode_id=str(ep.get("id") or ""), objects=objects,
                from_speaker=from_speaker, switch_t=switch_t,
                topic_image=topic_path, topic_label=label_for(topic_slug or ""),
                topic_alpha=t_alpha, topic_scale=t_scale,
            )
            proc.stdin.write(np.ascontiguousarray(frame).tobytes())
    finally:
        proc.stdin.close()
        code = proc.wait()
    if code != 0 or not out.is_file():
        raise RuntimeError(f"3d encode failed ({code})")
    _grade_like_a_camera(out)
    (work / "cues.json").write_text(json.dumps({"cues": cues, "mouth": track, "mouth_source": source}, indent=2), encoding="utf-8")
    paragraph = credits_paragraph()
    (work / "image_credits.json").write_text(
        json.dumps({"paragraph": paragraph, "items": collected_credits()}, indent=2),
        encoding="utf-8",
    )
    if paragraph:
        print(paragraph, flush=True)
    return cues


def _grade_like_a_camera(path: Path) -> None:
    """Warm window light and a soft edge. Audio is copied so the mouth stays in time."""
    graded = path.with_name(path.stem + "_graded.mp4")
    proc = subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(path),
            "-vf", "eq=saturation=0.90:gamma=1.04:contrast=1.03,vignette=angle=PI/6",
            "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "copy", "-movflags", "+faststart", str(graded),
        ],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    if proc.returncode == 0 and graded.is_file() and graded.stat().st_size > 1000:
        graded.replace(path)
    elif graded.is_file():
        graded.unlink()
