"""Compose unique 16:9 / 9:16 cartoon scenes from locked character cutouts."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageFilter

from pipeline.config import (
    ASSETS, CHALK, CHALK_LITTLE, CREAM, CREAM_LITTLE, CUTOUTS, DISPLAY,
    FONT_BOLD, FONT_REG, INK, NAVY, SKY_LITTLE, SUN, SUN_LITTLE, TEAL,
    TEAL_LITTLE, TOMATO, TOMATO_LITTLE, WHITE, WOOD,
)


def is_little(ep: dict | None) -> bool:
    return (ep or {}).get("band") == "little"


def pal(ep: dict | None) -> dict:
    if is_little(ep):
        return {
            "cream": CREAM_LITTLE, "sky": SKY_LITTLE, "chalk": CHALK_LITTLE,
            "sun": SUN_LITTLE, "teal": TEAL_LITTLE, "tomato": TOMATO_LITTLE,
            "caption": 44, "board": 56, "title": 76, "sub": 38, "quiz": 56, "name": 32,
        }
    return {
        "cream": CREAM, "sky": (168, 214, 232), "chalk": CHALK,
        "sun": SUN, "teal": TEAL, "tomato": TOMATO,
        "caption": 34, "board": 44, "title": 64, "sub": 32, "quiz": 48, "name": 28,
    }

W, H = 1920, 1080
SW, SH = 1080, 1920


@lru_cache(maxsize=8)
def _font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def font(bold: bool, size: int) -> ImageFont.FreeTypeFont:
    return _font(str(FONT_BOLD if bold else FONT_REG), size)


@lru_cache(maxsize=8)
def cutout(name: str) -> Image.Image:
    return Image.open(CUTOUTS / f"{name}.png").convert("RGBA")


@lru_cache(maxsize=1)
def logo() -> Image.Image:
    return Image.open(ASSETS / "logo.png").convert("RGBA")


def _paste(base: Image.Image, sprite: Image.Image, xy: tuple[int, int], height: int) -> None:
    if height != sprite.height:
        w = max(1, int(sprite.width * height / sprite.height))
        sprite = sprite.resize((w, height), Image.Resampling.LANCZOS)
    x, y = xy
    base.alpha_composite(sprite, (int(x), int(y)))


def _wrap(draw: ImageDraw.ImageDraw, text: str, fnt, max_w: int) -> list[str]:
    words = (text or "").split()
    if not words:
        return []
    lines, cur = [], words[0]
    for w in words[1:]:
        trial = f"{cur} {w}"
        if draw.textbbox((0, 0), trial, font=fnt)[2] <= max_w:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def classroom(ep: dict, scene: str) -> Image.Image:
    """Unique room + props per episode so videos are not interchangeable."""
    c = pal(ep)
    im = Image.new("RGBA", (W, H), c["cream"] + (255,))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, 150), fill=c["sky"] + (255,))
    d.rectangle((0, 820, W, H), fill=WOOD + (255,))
    d.rectangle((0, 812, W, 826), fill=(120, 80, 45, 255))
    d.rounded_rectangle((70, 80, 920, 340), 18, fill=c["chalk"] + (255,))
    d.rounded_rectangle((70, 80, 920, 340), 18, outline=(90, 60, 30, 255), width=8)
    title = ep.get("board") or ep.get("title") or ""
    bf = font(True, c["board"])
    gap = 70 if is_little(ep) else 58
    for i, line in enumerate(_wrap(d, title, bf, 780)[:3]):
        d.text((110, 110 + i * gap), line, font=bf, fill=WHITE)
    d.rounded_rectangle((1500, 80, 1860, 420), 12, fill=(210, 235, 250, 255), outline=NAVY + (255,), width=6)
    d.line((1680, 80, 1680, 420), fill=NAVY + (255,), width=4)
    d.line((1500, 250, 1860, 250), fill=NAVY + (255,), width=4)
    d.ellipse((1720, 110, 1820, 210), fill=c["sun"] + (255,))
    _props(d, im, ep.get("id", ""), scene)
    return im


def _props(d: ImageDraw.ImageDraw, im: Image.Image, eid: str, scene: str) -> None:
    d.rounded_rectangle((980, 620, 1480, 780), 10, fill=(196, 150, 96, 255))
    d.rectangle((1120, 780, 1180, 820), fill=(120, 80, 45, 255))
    d.rectangle((1280, 780, 1340, 820), fill=(120, 80, 45, 255))
    if eid == "ep01":  # volcano (posted)
        d.rounded_rectangle((1040, 700, 1420, 770), 8, fill=(70, 140, 90, 255))
        d.polygon([(1160, 700), (1230, 560), (1300, 700)], fill=(140, 90, 60, 255))
        d.ellipse((1210, 548, 1250, 575), fill=(80, 40, 30, 255))
        if scene in {"result", "hook"}:
            d.polygon([(1220, 548), (1190, 480), (1240, 520), (1270, 460), (1260, 548)], fill=TOMATO + (255,))
            d.ellipse((1200, 520, 1280, 580), fill=(255, 230, 180, 180))
        d.rectangle((1060, 640, 1100, 720), fill=(180, 40, 40, 255))
        d.ellipse((1056, 628, 1104, 648), fill=(180, 40, 40, 255))
        d.rounded_rectangle((1340, 650, 1410, 720), 6, fill=WHITE)
        d.text((1348, 668), "soda", font=font(True, 18), fill=INK)
    elif eid == "ep02":  # colours
        cols = [(255, 60, 60), (40, 110, 255), (255, 220, 30), (40, 190, 70), (255, 140, 30), (160, 70, 220)]
        for i, col in enumerate(cols):
            x = 1000 + (i % 6) * 78
            d.ellipse((x, 560, x + 70, 700), fill=col + (255,), outline=INK, width=3)
    elif eid == "ep03":  # water cycle bag
        d.rounded_rectangle((1080, 500, 1380, 740), 16, fill=(190, 230, 250, 180), outline=TEAL + (255,), width=5)
        d.ellipse((1120, 560, 1180, 600), fill=(120, 180, 230, 200))
        d.ellipse((1240, 620, 1290, 655), fill=(120, 180, 230, 200))
        d.ellipse((1180, 680, 1220, 705), fill=(120, 180, 230, 200))
    elif eid == "ep04":  # numbers 1-10
        for i in range(10):
            x = 990 + (i % 5) * 96
            y = 500 if i < 5 else 620
            d.rounded_rectangle((x, y, x + 84, y + 100), 12, fill=WHITE, outline=(255, 80, 70, 255), width=4)
            d.text((x + 18, y + 8), str(i + 1), font=font(True, 54), fill=NAVY)
    elif eid == "ep05":  # bean jar
        d.rounded_rectangle((1160, 540, 1300, 760), 8, fill=(210, 230, 230, 200), outline=(80, 120, 120, 255), width=4)
        d.ellipse((1180, 700, 1280, 750), fill=(230, 220, 190, 255))
        d.rectangle((1224, 600, 1238, 700), fill=(60, 150, 70, 255))
        d.ellipse((1210, 710, 1255, 745), fill=(90, 60, 30, 255))
    elif eid == "ep06":  # ABC blocks
        for i, (ch, col) in enumerate(zip("ABC", [(255, 80, 70), (40, 160, 255), (40, 190, 80)])):
            x = 1040 + i * 140
            d.rounded_rectangle((x, 520, x + 120, 760), 16, fill=col + (255,), outline=INK, width=4)
            d.text((x + 22, 560), ch, font=font(True, 110), fill=WHITE)
    elif eid == "ep07":  # magnets
        d.rounded_rectangle((1080, 620, 1220, 700), 8, fill=(80, 80, 90, 255))
        d.rounded_rectangle((1100, 600, 1200, 640), 6, fill=TOMATO + (255,))
        for i, x in enumerate(range(1280, 1440, 40)):
            d.ellipse((x, 700, x + 28, 728), fill=(200, 200, 210, 255), outline=INK)
        d.rounded_rectangle((1300, 560, 1460, 680), 8, fill=SUN + (255,))
    else:
        d.ellipse((1180, 600, 1320, 740), fill=TEAL_LITTLE + (255,))


def title_card(ep: dict) -> Image.Image:
    c = pal(ep)
    im = Image.new("RGBA", (W, H), c["cream"] + (255,))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, 18), fill=c["teal"] + (255,))
    d.rectangle((0, H - 18, W, H), fill=c["sun"] + (255,))
    lg = logo().resize((260, 260), Image.Resampling.LANCZOS)
    im.alpha_composite(lg, (80, 80))
    tf = font(True, c["title"])
    lines = _wrap(d, ep["title"], tf, 1100)
    y = 110
    for line in lines[:3]:
        d.text((380, y), line, font=tf, fill=NAVY)
        y += 86 if is_little(ep) else 80
    sub = "GoGo Smart Kids  ·  for Kids  ·  Ages 2-10"
    d.text((380, y + 8), sub, font=font(True, c["sub"]), fill=c["teal"])
    _paste(im, cutout("gobika"), (420, 430), 620)
    _paste(im, cutout("gokul"), (900, 460), 590)
    _paste(im, cutout("leela"), (1320, 400), 660)
    return im


def safety_card(ep: dict) -> Image.Image:
    im = classroom(ep, "safety")
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((160, 200, 1760, 820), 28, fill=(255, 248, 230, 245), outline=TOMATO + (255,), width=8)
    d.rounded_rectangle((160, 200, 1760, 310), 28, fill=TOMATO + (255,))
    # square off the bottom of the banner
    d.rectangle((160, 270, 1760, 310), fill=TOMATO + (255,))
    d.text((220, 220), "Safety first  ·  do this with an adult", font=font(True, 48), fill=WHITE)
    f = font(False, 36)
    y = 350
    for line in _wrap(d, ep.get("safety") or "", f, 1480):
        d.text((220, y), line, font=f, fill=INK)
        y += 52
    return im


def quiz_card(ep: dict, question: str, answer: str | None) -> Image.Image:
    im = classroom(ep, "quiz")
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((140, 180, 1780, 860), 28, fill=(255, 255, 255, 240), outline=TEAL + (255,), width=8)
    c = pal(ep)
    d.text((200, 210), "Recap quiz", font=font(True, 40 if is_little(ep) else 36), fill=c["teal"])
    qf = font(True, c["quiz"])
    y = 300
    for line in _wrap(d, question, qf, 1480):
        d.text((200, y), line, font=qf, fill=NAVY)
        y += 64
    if answer:
        y += 20
        d.text((200, y), "Answer", font=font(True, 32), fill=TOMATO)
        y += 50
        af = font(False, 40)
        for line in _wrap(d, answer, af, 1480):
            d.text((200, y), line, font=af, fill=INK)
            y += 54
    else:
        d.text((200, 700), "Think about it…", font=font(False, 36), fill=TEAL)
    return im


def recap_card(ep: dict, text: str) -> Image.Image:
    im = classroom(ep, "recap")
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((100, 200, 1820, 820), 28, fill=(255, 255, 255, 235), outline=CHALK + (255,), width=8)
    d.text((160, 230), "What we learned", font=font(True, 48 if is_little(ep) else 40), fill=pal(ep)["chalk"])
    f = font(True if is_little(ep) else False, 44 if is_little(ep) else 38)
    y = 320
    for line in _wrap(d, text, f, 1560):
        d.text((160, y), line, font=f, fill=INK)
        y += 54
    return im


def close_card(ep: dict) -> Image.Image:
    im = Image.new("RGBA", (W, H), pal(ep)["cream"] + (255,))
    d = ImageDraw.Draw(im)
    lg = logo().resize((300, 300), Image.Resampling.LANCZOS)
    im.alpha_composite(lg, (810, 80))
    msg = "Thanks for learning with us"
    f = font(True, 54)
    tw = d.textbbox((0, 0), msg, font=f)[2]
    d.text(((W - tw) // 2, 420), msg, font=f, fill=NAVY)
    teaser = ep.get("teaser") or ""
    if teaser:
        sf = font(False, 36)
        sw = d.textbbox((0, 0), teaser, font=sf)[2]
        d.text(((W - sw) // 2, 500), teaser, font=sf, fill=TEAL)
    _paste(im, cutout("gobika"), (280, 560), 500)
    _paste(im, cutout("gokul"), (800, 580), 480)
    _paste(im, cutout("leela"), (1280, 530), 530)
    return im


def scene_frame(ep: dict, scene: str, who: str, caption: str, extra: str = "") -> Image.Image:
    if scene == "title":
        im = title_card(ep)
    elif scene == "safety":
        im = safety_card(ep)
    elif scene == "quiz":
        im = quiz_card(ep, caption, None)
        caption = ""
    elif scene == "quiz_answer":
        im = quiz_card(ep, extra or "", caption)
        caption = ""
    elif scene == "recap":
        im = recap_card(ep, caption)
        caption = ""
    elif scene == "close":
        im = close_card(ep)
    else:
        im = classroom(ep, scene)
        # characters
        layout = {
            "leela": [("leela", 40, 360, 710), ("gobika", 1180, 450, 620), ("gokul", 1500, 470, 600)],
            "gobika": [("gobika", 60, 360, 710), ("gokul", 1280, 470, 600), ("leela", 1560, 400, 660)],
            "gokul": [("gokul", 80, 370, 700), ("gobika", 1240, 450, 620), ("leela", 1560, 400, 660)],
        }.get(who, [("leela", 40, 360, 710), ("gobika", 1180, 450, 620), ("gokul", 1500, 470, 600)])
        for name, x, y, hgt in layout:
            _paste(im, cutout(name), (x, y), hgt)
        # name pill
        if who in DISPLAY:
            d = ImageDraw.Draw(im)
            label = DISPLAY[who]
            nf = font(True, pal(ep)["name"])
            tw = d.textbbox((0, 0), label, font=nf)[2]
            d.rounded_rectangle((40, 740, 80 + tw, 800), 16, fill=NAVY + (230,))
            d.text((60, 748), label, font=nf, fill=WHITE)

    if caption and scene not in {"quiz", "quiz_answer", "recap", "safety", "title"}:
        d = ImageDraw.Draw(im)
        csz = pal(ep)["caption"]
        cf = font(True if is_little(ep) else False, csz)
        lines = _wrap(d, caption, cf, 1700)[:3]
        lh = csz + 12
        box_h = 40 + lh * len(lines)
        top = H - 40 - box_h
        d.rounded_rectangle((80, top, W - 80, H - 36), 18, fill=(255, 255, 255, 235), outline=NAVY + (255,), width=3)
        for i, line in enumerate(lines):
            d.text((110, top + 16 + i * lh), line, font=cf, fill=INK)

    # small logo
    lg = logo().resize((110, 110), Image.Resampling.LANCZOS)
    im.alpha_composite(lg, (W - 140, 20))
    return im


def short_frame(ep: dict, scene: str, who: str, caption: str) -> Image.Image:
    im = Image.new("RGBA", (SW, SH), CREAM + (255,))
    d = ImageDraw.Draw(im)
    c = pal(ep)
    d.rectangle((0, 0, SW, 160), fill=c["teal"] + (255,))
    # Keep main text out of Shorts overlays (top 15% = 288px, bottom 25% = 1440px).
    d.text((40, 310), "GoGo Smart Kids  ·  Ages 2-10", font=font(True, 36), fill=c["teal"])
    title = ep.get("short_title") or ep.get("title") or ""
    y = 360
    tf = font(True, 50 if is_little(ep) else 44)
    for line in _wrap(d, title, tf, 900)[:2]:
        d.text((40, y), line, font=tf, fill=NAVY)
        y += 60
    # unique mid illustration: reuse 16:9 classroom cropped/scaled
    wide = classroom(ep, scene or "hook")
    # scale to width and crop
    scale = SW / wide.width
    rw, rh = SW, int(wide.height * scale)
    wide = wide.resize((rw, rh), Image.Resampling.LANCZOS)
    im.alpha_composite(wide, (0, 480))
    speaker = who if who in DISPLAY else "gobika"
    _paste(im, cutout(speaker), (40, 900), 620)
    if caption:
        cf = font(True, 46 if is_little(ep) else 40)
        lines = _wrap(d, caption, cf, 980)[:4]
        top = 1180
        d.rounded_rectangle((30, top, SW - 30, 1420), 20, fill=(255, 255, 255, 240), outline=NAVY + (255,), width=4)
        lh = 58 if is_little(ep) else 52
        for i, line in enumerate(lines):
            d.text((50, top + 16 + i * lh), line, font=cf, fill=INK)
    lg = logo().resize((120, 120), Image.Resampling.LANCZOS)
    im.alpha_composite(lg, (40, 20))
    return im
