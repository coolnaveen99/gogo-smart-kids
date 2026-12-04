"""Ages 9-15 look: topic backgrounds, a big cast, camera motion, and a key-point board.

Used by talk3d when an episode has band "teen". Everything here is local
(PIL + numpy). Backgrounds are drawn in code and cached under .cache/look.
"""
from __future__ import annotations

import math
import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from pipeline.config import FONT_BOLD, FONT_REG, ROOT

CACHE = ROOT / ".cache" / "look"
OVER = 1.16  # background is drawn larger so the camera can push in and pan
THEMES = ("space", "lab", "board", "tech", "body", "nature", "quiz", "code")


def _font(size: int, bold: bool = True):
    path = FONT_BOLD if bold else FONT_REG
    return ImageFont.truetype(str(path), size) if path.is_file() else ImageFont.load_default()


def _gradient(size, top, bottom) -> Image.Image:
    w, h = size
    t = np.linspace(0, 1, h)[:, None, None]
    arr = (np.array(top)[None, None, :] * (1 - t) + np.array(bottom)[None, None, :] * t)
    return Image.fromarray(np.repeat(arr, w, axis=1).astype(np.uint8), "RGB")


def _draw_theme(theme: str, size: tuple[int, int]) -> Image.Image:
    w, h = size
    rnd = random.Random(theme)
    if theme == "space":
        im = _gradient(size, (8, 10, 34), (40, 14, 66))
        glow = Image.new("RGB", size, (0, 0, 0))
        g = ImageDraw.Draw(glow)
        for _ in range(6):
            x, y, r = rnd.randint(0, w), rnd.randint(0, h), rnd.randint(200, 480)
            g.ellipse((x - r, y - r, x + r, y + r), fill=rnd.choice([(70, 30, 120), (20, 60, 130), (120, 30, 90)]))
        im = Image.blend(im, glow.filter(ImageFilter.GaussianBlur(160)), 0.55)
        d = ImageDraw.Draw(im)
        for _ in range(900):
            x, y = rnd.randint(0, w), rnd.randint(0, h)
            b = rnd.randint(140, 255)
            s = rnd.choice([1, 1, 1, 2, 2, 3])
            d.ellipse((x, y, x + s, y + s), fill=(b, b, min(255, b + 20)))
        for cx, cy, r, col, ring in ((0.18, 0.22, 90, (230, 150, 70), True), (0.46, 0.12, 40, (120, 190, 255), False), (0.08, 0.78, 140, (200, 90, 70), False)):
            x, y = int(w * cx), int(h * cy)
            for k in range(r, 0, -2):
                f = k / r
                c = tuple(int(v * (0.45 + 0.55 * (1 - f) ** 0.5)) for v in col)
                o = int(r * 0.3 * (1 - f))
                d.ellipse((x - k + o, y - k - o, x + k + o, y + k - o), fill=c)
            if ring:
                d.ellipse((x - r * 2, y - r // 3, x + r * 2, y + r // 3), outline=(240, 210, 160), width=6)
        return im
    if theme == "lab":
        im = _gradient(size, (196, 226, 230), (120, 160, 170))
        d = ImageDraw.Draw(im)
        for row in (0.22, 0.45):
            y = int(h * row)
            d.rectangle((0, y, w, y + 18), fill=(120, 90, 60))
            x = 40
            while x < w - 60:
                col = rnd.choice([(80, 200, 120), (240, 120, 80), (90, 150, 240), (240, 210, 70), (200, 100, 220)])
                fw = rnd.randint(40, 80)
                fh = rnd.randint(70, 140)
                if rnd.random() < 0.5:
                    d.polygon([(x, y), (x + fw, y), (x + fw * 0.62, y - fh * 0.6), (x + fw * 0.62, y - fh), (x + fw * 0.38, y - fh), (x + fw * 0.38, y - fh * 0.6)], fill=(230, 240, 245))
                    d.polygon([(x + 6, y), (x + fw - 6, y), (x + fw * 0.62, y - fh * 0.45), (x + fw * 0.38, y - fh * 0.45)], fill=col)
                else:
                    d.rounded_rectangle((x, y - fh, x + fw * 0.6, y), 10, fill=(230, 240, 245))
                    d.rounded_rectangle((x + 4, y - fh * 0.55, x + fw * 0.6 - 4, y - 4), 8, fill=col)
                x += fw + rnd.randint(30, 90)
        d.rectangle((0, int(h * 0.80), w, h), fill=(70, 80, 92))
        d.rectangle((0, int(h * 0.80), w, int(h * 0.82)), fill=(210, 215, 220))
        return im.filter(ImageFilter.GaussianBlur(3))
    if theme == "board":
        im = _gradient(size, (238, 214, 180), (205, 170, 130))
        d = ImageDraw.Draw(im)
        x0, y0, x1, y1 = int(w * 0.04), int(h * 0.08), int(w * 0.96), int(h * 0.74)
        d.rectangle((x0 - 22, y0 - 22, x1 + 22, y1 + 22), fill=(130, 84, 44))
        d.rectangle((x0, y0, x1, y1), fill=(34, 84, 62))
        f = _font(64, False)
        chalk = (210, 230, 215)
        for txt, fx, fy in (("a² + b² = c²", 0.10, 0.16), ("½ = 50%", 0.62, 0.14), ("x + 3 = 7", 0.40, 0.48), ("¾ > ⅔ ?", 0.75, 0.55), ("π ≈ 3.14", 0.12, 0.58), ("2ⁿ", 0.52, 0.26)):
            d.text((int(w * fx), int(h * fy)), txt, font=f, fill=chalk)
        d.polygon([(int(w * 0.30), int(h * 0.42)), (int(w * 0.38), int(h * 0.42)), (int(w * 0.30), int(h * 0.26))], outline=chalk, width=4)
        d.ellipse((int(w * 0.84), int(h * 0.22), int(w * 0.92), int(h * 0.36)), outline=chalk, width=4)
        d.rectangle((0, int(h * 0.86), w, h), fill=(150, 110, 75))
        return im.filter(ImageFilter.GaussianBlur(2))
    if theme in ("tech", "code"):
        im = _gradient(size, (10, 22, 48), (6, 40, 70) if theme == "tech" else (18, 24, 34))
        d = ImageDraw.Draw(im)
        if theme == "tech":
            for _ in range(70):
                x, y = rnd.randint(0, w), rnd.randint(0, h)
                pts = [(x, y)]
                for _ in range(rnd.randint(2, 5)):
                    if rnd.random() < 0.5:
                        x += rnd.choice([-1, 1]) * rnd.randint(60, 260)
                    else:
                        y += rnd.choice([-1, 1]) * rnd.randint(60, 200)
                    pts.append((x, y))
                d.line(pts, fill=(40, 140, 200), width=3)
                d.ellipse((x - 7, y - 7, x + 7, y + 7), fill=(90, 220, 255))
        else:
            f = _font(34, False)
            words = ["if", "else", "for", "while", "print(", "x = x + 1", "def", "return", "True", "[0, 1, 2]", "{ }", "==", "loop"]
            for row in range(0, h, 58):
                x = rnd.randint(-80, 40)
                while x < w:
                    t = rnd.choice(words)
                    d.text((x, row), t, font=f, fill=rnd.choice([(60, 170, 120), (80, 140, 220), (200, 160, 80), (110, 120, 140)]))
                    x += int(d.textlength(t, font=f)) + rnd.randint(30, 90)
        return im.filter(ImageFilter.GaussianBlur(2.5))
    if theme == "body":
        im = _gradient(size, (250, 210, 210), (190, 90, 110))
        d = ImageDraw.Draw(im)
        for _ in range(60):
            x, y, r = rnd.randint(0, w), rnd.randint(0, h), rnd.randint(30, 110)
            d.ellipse((x - r, y - r // 1.6, x + r, y + r // 1.6), fill=(220, 70, 80), outline=(160, 40, 60), width=6)
            d.ellipse((x - r // 3, y - r // 5, x + r // 3, y + r // 5), fill=(190, 50, 70))
        return im.filter(ImageFilter.GaussianBlur(6))
    if theme == "nature":
        im = _gradient(size, (120, 190, 250), (210, 240, 255))
        d = ImageDraw.Draw(im)
        d.ellipse((int(w * 0.78), int(h * 0.06), int(w * 0.92), int(h * 0.30)), fill=(255, 220, 90))
        for i, col in enumerate(((90, 170, 80), (60, 140, 60), (40, 110, 50))):
            base = int(h * (0.62 + i * 0.1))
            pts = [(0, h)] + [(x, base - int(60 * math.sin(x / (260 + i * 90) + i))) for x in range(0, w + 40, 40)] + [(w, h)]
            d.polygon(pts, fill=col)
        for _ in range(40):
            x, y = rnd.randint(0, w), rnd.randint(int(h * 0.6), h)
            d.ellipse((x, y, x + 30, y + 16), fill=(130, 200, 90))
        return im.filter(ImageFilter.GaussianBlur(2))
    # quiz
    im = Image.new("RGB", size, (60, 20, 110))
    d = ImageDraw.Draw(im)
    cx, cy = w // 2, int(h * 0.55)
    for k in range(24):
        a0, a1 = k * 15, k * 15 + 7.5
        d.pieslice((cx - w, cy - w, cx + w, cy + w), a0, a1, fill=(110, 40, 170) if k % 2 else (230, 120, 40))
    return im.filter(ImageFilter.GaussianBlur(4))


def background(theme: str, wide: bool) -> np.ndarray:
    theme = theme if theme in THEMES else "board"
    size = (1920, 1080) if wide else (1080, 1920)
    big = (int(size[0] * OVER), int(size[1] * OVER))
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{theme}_{big[0]}x{big[1]}.png"
    if not path.is_file():
        _draw_theme(theme, big).save(path)
    return np.asarray(Image.open(path).convert("RGB"))


_BG: dict[tuple[str, bool], np.ndarray] = {}


def camera(theme: str, wide: bool, now: float, scene: int) -> np.ndarray:
    """Ken Burns: a slow push-in per scene with a gentle drift."""
    key = (theme, wide)
    if key not in _BG:
        _BG[key] = background(theme, wide)
    big = _BG[key]
    out_w, out_h = (1920, 1080) if wide else (1080, 1920)
    bh, bw = big.shape[:2]
    phase = (now % 12.0) / 12.0
    zoom = 1.0 + 0.10 * (0.5 - 0.5 * math.cos(2 * math.pi * phase))  # 1.00..1.10..1.00
    cw, ch = min(bw, int(out_w / zoom)), min(bh, int(out_h / zoom))
    drift = math.sin(now * 0.21 + scene)
    x = int((bw - cw) * (0.5 + 0.45 * drift))
    y = int((bh - ch) * (0.5 + 0.35 * math.cos(now * 0.17 + scene)))
    crop = Image.fromarray(big[y:y + ch, x:x + cw])
    return np.array(crop.resize((out_w, out_h), Image.Resampling.BILINEAR))


def _ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def _diagram(draw: ImageDraw.ImageDraw, theme: str, box: tuple[int, int, int, int], now: float) -> None:
    """A small moving diagram in the corner of the board."""
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    r = min(x1 - x0, y1 - y0) // 2 - 6
    if theme == "space":
        draw.ellipse((cx - 22, cy - 22, cx + 22, cy + 22), fill=(255, 200, 60))
        for k, (rr, sp, col) in enumerate(((r * 0.5, 1.6, (120, 190, 255)), (r * 0.9, 0.9, (230, 120, 80)))):
            draw.ellipse((cx - rr, cy - rr * 0.45, cx + rr, cy + rr * 0.45), outline=(150, 150, 190), width=2)
            a = now * sp + k
            px, py = cx + rr * math.cos(a), cy + rr * 0.45 * math.sin(a)
            draw.ellipse((px - 10, py - 10, px + 10, py + 10), fill=col)
    elif theme == "board":
        frac = (now * 0.25) % 1.0
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(255, 255, 255), width=4)
        draw.pieslice((cx - r, cy - r, cx + r, cy + r), -90, -90 + 360 * frac, fill=(255, 200, 60))
    elif theme in ("tech", "code"):
        for k in range(4):
            rr = (r * ((now * 0.6 + k / 4) % 1.0))
            draw.arc((cx - rr, cy - rr, cx + rr, cy + rr), 200, 340, fill=(90, 220, 255), width=4)
        draw.rectangle((cx - 8, cy - 4, cx + 8, cy + r * 0.8), fill=(220, 230, 240))
    elif theme == "body":
        s = 1.0 + 0.18 * max(0.0, math.sin(now * 2 * math.pi * 1.2)) ** 4
        rr = r * 0.55 * s
        draw.ellipse((cx - rr, cy - rr * 0.9, cx, cy + rr * 0.3), fill=(230, 50, 70))
        draw.ellipse((cx, cy - rr * 0.9, cx + rr, cy + rr * 0.3), fill=(230, 50, 70))
        draw.polygon([(cx - rr * 0.97, cy - rr * 0.2), (cx + rr * 0.97, cy - rr * 0.2), (cx, cy + rr)], fill=(230, 50, 70))
    elif theme == "nature":
        draw.ellipse((cx - 26, cy - r + 4, cx + 26, cy - r + 56), fill=(255, 210, 60))
        for k in range(6):
            yy = cy - r + 70 + ((now * 60 + k * 30) % (r * 1.2))
            draw.line((cx - 40 + k * 16, yy, cx - 46 + k * 16, yy + 18), fill=(255, 230, 120), width=3)
        draw.polygon([(cx, cy + r), (cx - 30, cy + r * 0.3), (cx, cy + r * 0.45), (cx + 30, cy + r * 0.3)], fill=(80, 190, 90))
    elif theme == "lab":
        draw.polygon([(cx - r * 0.6, cy + r), (cx + r * 0.6, cy + r), (cx + 14, cy - r * 0.2), (cx + 14, cy - r), (cx - 14, cy - r), (cx - 14, cy - r * 0.2)], outline=(255, 255, 255), width=4)
        for k in range(5):
            t = (now * 0.7 + k / 5) % 1.0
            bx = cx + math.sin(k * 2.1 + now) * r * 0.3
            by = cy + r * 0.85 - t * r * 1.6
            draw.ellipse((bx - 8, by - 8, bx + 8, by + 8), outline=(120, 230, 160), width=3)
    else:
        bob = abs(math.sin(now * 3)) * 18
        f = _font(int(r * 1.4))
        draw.text((cx, cy - bob), "?", font=f, fill=(255, 210, 60), anchor="mm")


def board(frame: np.ndarray, title: str, points: list[tuple[str, float]], now: float, theme: str, wide: bool) -> np.ndarray:
    """Dark card with the lesson title and key points that slide in."""
    h, w = frame.shape[:2]
    box = (50, 60, int(w * 0.52), int(h * 0.74)) if wide else (50, 80, w - 50, int(h * 0.40))
    im = Image.fromarray(frame).convert("RGBA")
    layer = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle(box, 34, fill=(14, 18, 30, 205), outline=(255, 214, 64, 230), width=4)
    tsize = 54 if wide else 56
    tf = _font(tsize)
    tx, ty = box[0] + 40, box[1] + 30
    dia = (box[2] - 250, box[1] + 20, box[2] - 20, box[1] + 250)
    max_w = dia[0] - tx - 10
    words, rows, cur = title.split(), [], ""
    for wd in words:
        cand = (cur + " " + wd).strip()
        if d.textlength(cand, font=tf) > max_w and cur:
            rows.append(cur)
            cur = wd
        else:
            cur = cand
    if cur:
        rows.append(cur)
    for i, row in enumerate(rows[:2]):
        d.text((tx, ty + i * (tsize + 8)), row, font=tf, fill=(255, 214, 64, 255))
    _diagram(d, theme, dia, now)
    pf = _font(42 if wide else 44, bold=False)
    y = max(ty + 2 * (tsize + 8) + 24, dia[3] + 10)
    for text, born in points[-4:]:
        t = _ease((now - born) / 0.4)
        if t <= 0:
            continue
        alpha = int(255 * t)
        off = int((1 - t) * 60)
        d.ellipse((tx + off, y + 14, tx + off + 20, y + 34), fill=(255, 214, 64, alpha))
        lines_, cur = [], ""
        for wd in text.split():
            cand = (cur + " " + wd).strip()
            if d.textlength(cand, font=pf) > box[2] - tx - 90 and cur:
                lines_.append(cur)
                cur = wd
            else:
                cur = cand
        if cur:
            lines_.append(cur)
        for ln in lines_[:2]:
            d.text((tx + 40 + off, y), ln, font=pf, fill=(255, 255, 255, alpha))
            y += 54
        y += 18
        if y > box[3] - 60:
            break
    return np.array(Image.alpha_composite(im, layer).convert("RGB"))


def slots(wide: bool, h: int, w: int, speaker: str) -> list[tuple[str, int, int, int]]:
    """(name, centre x, top y, sprite height). The speaker is the closest and biggest."""
    big = int(h * 1.75) if wide else int(h * 0.98)
    small = int(big * 0.80)
    if wide:
        places = {"gobika": 0.60, "leela": 0.77, "gokul": 0.94}
        top_big, top_small = int(h * 0.02), int(h * 0.14)
    else:
        places = {"gobika": 0.20, "leela": 0.50, "gokul": 0.80}
        top_big, top_small = int(h * 0.42), int(h * 0.48)
    order = [n for n in ("gobika", "gokul", "leela") if n != speaker] + [speaker]
    out = []
    for name in order:
        hgt = big if name == speaker else small
        top = top_big if name == speaker else top_small
        out.append((name, int(w * places[name]), top, hgt))
    return out


def caption_box(wide: bool, w: int, h: int) -> tuple[int, int, int]:
    """x start, y start, right limit for captions."""
    if wide:
        return 60, int(h * 0.80), int(w * 0.56)
    return 60, int(h * 0.80), w - 60
