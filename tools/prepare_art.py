#!/usr/bin/env python3
"""Crop character cutouts from the locked art and make a transparent logo."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
ART = Path(__file__).resolve().parents[1] / "assets" / "source"
LOCAL_ART = Path("/workspace/kids-channel/art")
if LOCAL_ART.exists() and not (ART / "characters_v2.png").exists():
    ART = LOCAL_ART
OUT = ROOT / "assets" / "cutouts"
# Gap between Gobika and Gokul on characters_v2.png (see tools notes).
KIDS_SPLIT_X = 1436


def flood_alpha(im: Image.Image, thresh: int = 248) -> Image.Image:
    im = im.convert("RGBA")
    arr = np.array(im)
    h, w = arr.shape[:2]
    rgb = arr[:, :, :3].astype(np.int16)
    near = (rgb.min(axis=2) >= thresh) & (rgb.max(axis=2) - rgb.min(axis=2) <= 14)
    seen = np.zeros((h, w), dtype=bool)
    stack = []
    for x in range(w):
        if near[0, x]:
            stack.append((0, x))
        if near[h - 1, x]:
            stack.append((h - 1, x))
    for y in range(h):
        if near[y, 0]:
            stack.append((y, 0))
        if near[y, w - 1]:
            stack.append((y, w - 1))
    while stack:
        y, x = stack.pop()
        if seen[y, x] or not near[y, x]:
            continue
        seen[y, x] = True
        if y:
            stack.append((y - 1, x))
        if y + 1 < h:
            stack.append((y + 1, x))
        if x:
            stack.append((y, x - 1))
        if x + 1 < w:
            stack.append((y, x + 1))
    arr[:, :, 3] = np.where(seen, 0, arr[:, :, 3])
    # Internal near-white holes in the lower half (between legs), not socks:
    # socks sit on the figure and are smaller; fill only large holes.
    alpha = arr[:, :, 3]
    hole = near & (alpha > 0)
    # Keep only hole pixels in the lower 50%
    hole[: h // 2] = False
    # Connected components of holes; drop tiny ones (sock highlights)
    vis = np.zeros_like(hole)
    ys, xs = np.where(hole)
    for y0, x0 in zip(ys, xs):
        if vis[y0, x0]:
            continue
        stack = [(y0, x0)]
        comp = []
        while stack:
            y, x = stack.pop()
            if vis[y, x] or not hole[y, x]:
                continue
            vis[y, x] = True
            comp.append((y, x))
            if y:
                stack.append((y - 1, x))
            if y + 1 < h:
                stack.append((y + 1, x))
            if x:
                stack.append((y, x - 1))
            if x + 1 < w:
                stack.append((y, x + 1))
        if len(comp) >= 80:
            for y, x in comp:
                arr[y, x, 3] = 0
    return Image.fromarray(arr)


def largest_component(im: Image.Image) -> Image.Image:
    arr = np.array(im)
    on = arr[:, :, 3] > 20
    h, w = on.shape
    vis = np.zeros_like(on)
    best = []
    ys, xs = np.where(on)
    for y0, x0 in zip(ys, xs):
        if vis[y0, x0]:
            continue
        stack = [(y0, x0)]
        comp = []
        while stack:
            y, x = stack.pop()
            if y < 0 or x < 0 or y >= h or x >= w or vis[y, x] or not on[y, x]:
                continue
            vis[y, x] = True
            comp.append((y, x))
            stack.extend(((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)))
        if len(comp) > len(best):
            best = comp
    keep = np.zeros_like(on)
    for y, x in best:
        keep[y, x] = True
    arr[:, :, 3] = np.where(keep, arr[:, :, 3], 0)
    return Image.fromarray(arr)


def tight(im: Image.Image, pad: int = 6) -> Image.Image:
    bbox = im.getbbox()
    if not bbox:
        return im
    l, t, r, b = bbox
    l, t = max(0, l - pad), max(0, t - pad)
    r, b = min(im.width, r + pad), min(im.height, b + pad)
    return im.crop((l, t, r, b))


def save_cut(im: Image.Image, name: str, max_h: int = 1100) -> None:
    im = tight(largest_component(flood_alpha(im)))
    # Light defringe
    im = im.filter(ImageFilter.UnsharpMask(radius=0.6, percent=40, threshold=2))
    if im.height > max_h:
        w = max(1, int(im.width * max_h / im.height))
        im = im.resize((w, max_h), Image.Resampling.LANCZOS)
    path = OUT / f"{name}.png"
    im.save(path, optimize=True)
    print(f"wrote {path} {im.size} {path.stat().st_size} bytes")


def logo_round() -> None:
    im = Image.open(ART / "logo_gogo_smart_1024.png").convert("RGBA")
    w, h = im.size
    cx, cy, r = w / 2, h / 2, min(w, h) / 2 - 8
    yy, xx = np.ogrid[:h, :w]
    mask = (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r
    arr = np.array(im)
    arr[:, :, 3] = np.where(mask, 255, 0)
    out = Image.fromarray(arr).resize((512, 512), Image.Resampling.LANCZOS)
    dest = ROOT / "assets" / "logo.png"
    out.save(dest, optimize=True)
    print(f"wrote {dest} {out.size}")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    kids = Image.open(ART / "characters_v2.png")
    mentor = Image.open(ART / "mentor.png")
    save_cut(kids.crop((0, 0, KIDS_SPLIT_X, kids.height)), "gobika")
    save_cut(kids.crop((KIDS_SPLIT_X, 0, kids.width, kids.height)), "gokul")
    # Mentor figure lives on the right half of a wide canvas.
    save_cut(mentor.crop((1050, 0, mentor.width, mentor.height)), "leela")
    logo_round()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
