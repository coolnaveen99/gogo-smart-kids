"""The children do the step on the table. The picture changes with the action.

A colour lesson shows the blue bottle, the pour, the yellow pour, then green.
Every other lesson shows the child take that step's object and do the action.
"""
from __future__ import annotations

from PIL import Image, ImageDraw

BLUE = (36, 104, 230)
YELLOW = (245, 196, 24)
GREEN = (42, 168, 72)
WHITE = (248, 248, 246)
INK = (32, 36, 42)
WOOD = (214, 176, 122)
WOOD_DARK = (168, 124, 72)


def _mix(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _bottle(draw: ImageDraw.ImageDraw, x: int, y: int, colour: tuple[int, int, int], tilt: float) -> None:
    """A small paint bottle. tilt 0 stands up, 1 pours to the right."""
    body = [
        (x - 28, y - 70),
        (x + 28, y - 70),
        (x + 34, y + 10),
        (x - 22, y + 10),
    ]
    if tilt > 0.2:
        shift = int(46 * tilt)
        body = [(px + shift, py - int(36 * tilt)) for px, py in body]
    draw.polygon(body, fill=colour, outline=INK)
    if tilt < 0.25:
        shine = _mix(colour, (255, 255, 255), 0.28)
        draw.polygon([(x - 16, y - 58), (x - 6, y - 58), (x - 2, y - 4), (x - 14, y - 4)], fill=shine)
    neck = (x - 10, y - 96, x + 10, y - 68)
    if tilt > 0.2:
        neck = (neck[0] + int(30 * tilt), neck[1] - int(20 * tilt), neck[2] + int(50 * tilt), neck[3] - int(28 * tilt))
    draw.rounded_rectangle(neck, 4, fill=(230, 230, 226), outline=INK)


def _plate(draw: ImageDraw.ImageDraw, cx: int, cy: int, fill: tuple[int, int, int], level: float) -> None:
    draw.ellipse((cx - 150, cy - 46, cx + 150, cy + 46), fill=(236, 236, 232), outline=INK, width=4)
    if level <= 0.02:
        return
    inset = int(18 + (1.0 - level) * 40)
    draw.ellipse((cx - 150 + inset, cy - 46 + inset // 3, cx + 150 - inset, cy + 46 - inset // 3), fill=fill)


def draw_colour(step: int, progress: float, size: tuple[int, int]) -> Image.Image:
    """Blue bottle, pour into the plate, then yellow poured onto the blue."""
    w, h = size
    im = Image.new("RGB", size, WOOD)
    draw = ImageDraw.Draw(im)
    draw.rectangle((0, int(h * 0.72), w, h), fill=WOOD_DARK)
    t = max(0.0, min(1.0, progress))
    cx, cy = w // 2, int(h * 0.58)
    plate_fill = WHITE
    plate_level = 0.0
    if step <= 1:
        plate_fill, plate_level = WHITE, 0.0
    elif step == 2:
        plate_fill, plate_level = BLUE, 0.25 + 0.75 * t
    elif step == 3:
        plate_fill, plate_level = BLUE, 1.0
    else:
        plate_fill, plate_level = _mix(BLUE, GREEN, t), 1.0
    _plate(draw, cx, cy, plate_fill, plate_level)
    # Paper stays on the table the whole time.
    draw.rounded_rectangle((w - 220, 36, w - 36, 150), 8, fill=(252, 252, 248), outline=INK)
    blue_tilt = 0.85 if step == 2 else (0.25 if step == 1 else 0.0)
    yellow_tilt = 0.85 if step >= 4 else (0.25 if step == 3 else 0.0)
    blue_y = 210 - (40 if step in (1, 2) else 0)
    yellow_y = 210 - (40 if step >= 3 else 0)
    _bottle(draw, int(w * 0.22), blue_y, BLUE, blue_tilt)
    _bottle(draw, int(w * 0.78), yellow_y, YELLOW, yellow_tilt)
    if step == 2:
        x0, y0 = int(w * 0.30), 150
        for i in range(8):
            drop_y = y0 + int((cy - y0) * ((i / 8) * t))
            draw.ellipse((x0 - 8, drop_y, x0 + 8, drop_y + 18), fill=BLUE)
    if step >= 4:
        x0, y0 = int(w * 0.70), 150
        for i in range(8):
            drop_y = y0 + int((cy - y0) * ((i / 8) * t))
            draw.ellipse((x0 - 8, drop_y, x0 + 8, drop_y + 18), fill=YELLOW)
    return im


def draw_shapes(step: int, progress: float, size: tuple[int, int]) -> Image.Image:
    """The shape being named grows on the table. A circle is not a square."""
    w, h = size
    im = Image.new("RGB", size, (186, 220, 245))
    draw = ImageDraw.Draw(im)
    draw.rectangle((0, int(h * 0.78), w, h), fill=WOOD)
    cx, cy = w // 2, int(h * 0.40)
    colours = ((214, 64, 52), (48, 128, 214), (240, 186, 32), (42, 160, 78))

    def circle(x: int, y: int, r: int, colour: tuple[int, int, int]) -> None:
        draw.ellipse((x - r, y - r, x + r, y + r), fill=colour, outline=INK, width=4)
        draw.ellipse((x - int(r * 0.7), y - int(r * 0.7), x - int(r * 0.2), y - int(r * 0.2)), fill=_mix(colour, (255, 255, 255), 0.4))

    def square(x: int, y: int, s: int, colour: tuple[int, int, int]) -> None:
        draw.rounded_rectangle((x - s, y - s, x + s, y + s), 10, fill=colour, outline=INK, width=4)

    def triangle(x: int, y: int, s: int, colour: tuple[int, int, int]) -> None:
        draw.polygon([(x, y - s), (x - s, y + int(s * 0.8)), (x + s, y + int(s * 0.8))], fill=colour, outline=INK)

    def rectangle(x: int, y: int, s: int, colour: tuple[int, int, int]) -> None:
        draw.rounded_rectangle((x - int(s * 1.5), y - s, x + int(s * 1.5), y + s), 10, fill=colour, outline=INK, width=4)

    makers = (circle, square, triangle, rectangle)
    if step <= 1 or step >= 6:
        gap = w // 5
        for index, maker in enumerate(makers):
            maker(gap + index * gap, cy, int(min(w, h) * 0.08), colours[index])
        return im
    shown = min(max(step - 2, 0), 3)
    makers[shown](cx, cy, int(min(w, h) * (0.16 + 0.06 * progress)), colours[shown])
    return im


def draw_rocket(step: int, progress: float, size: tuple[int, int]) -> Image.Image:
    """Air leaves the balloon one way. The balloon, then the rocket, goes the other way."""
    w, h = size
    t = max(0.0, min(1.0, progress))
    sky = (186, 220, 245)
    if step >= 7:
        sky = (16, 22, 54)
    im = Image.new("RGB", size, sky)
    draw = ImageDraw.Draw(im)
    draw.rectangle((0, int(h * 0.78), w, h), fill=(92, 140, 72) if step < 7 else (28, 32, 48))
    string_y = int(h * 0.62)
    draw.line((36, string_y, w - 36, string_y), fill=(70, 74, 82), width=4)
    if step <= 1:
        bx, puff = int(w * 0.30), 0.0
    elif step == 2:
        bx, puff = int(w * 0.32), 0.15
    elif step == 3:
        bx, puff = int(w * (0.36 + 0.08 * t)), 0.55 + 0.45 * t
    elif step == 4:
        bx, puff = int(w * (0.50 + 0.10 * t)), 1.0
    elif step == 5:
        bx, puff = int(w * (0.66 + 0.08 * t)), 1.0
    else:
        bx, puff = int(w * 0.74), 0.0
    draw.ellipse((bx - 46, string_y - 128, bx + 46, string_y - 22), fill=(214, 48, 46), outline=INK, width=3)
    draw.ellipse((bx - 28, string_y - 112, bx - 8, string_y - 84), fill=(255, 150, 140))
    draw.polygon(
        [(bx - 10, string_y - 22), (bx + 10, string_y - 22), (bx + 5, string_y - 4), (bx - 5, string_y - 4)],
        fill=(214, 48, 46),
        outline=INK,
    )
    if puff > 0:
        for i in range(5):
            px = bx - 28 - int((36 + i * 26) * puff)
            py = string_y - 8
            radius = 8 + i * 3
            draw.ellipse((px - radius, py - radius, px + radius, py + radius), fill=(236, 240, 244), outline=(170, 180, 190))
    if step >= 6:
        lift = int(h * (0.22 + 0.28 * t)) if step == 6 else int(h * 0.50)
        rx = w // 2
        ry = int(h * 0.70) - lift
        draw.polygon([(rx - 26, ry + 10), (rx, ry - 34), (rx + 26, ry + 10)], fill=(214, 48, 46), outline=INK)
        draw.rounded_rectangle((rx - 26, ry + 8, rx + 26, ry + 110), 10, fill=(244, 244, 246), outline=INK, width=3)
        draw.polygon([(rx - 26, ry + 78), (rx - 52, ry + 118), (rx - 26, ry + 108)], fill=(214, 48, 46))
        draw.polygon([(rx + 26, ry + 78), (rx + 52, ry + 118), (rx + 26, ry + 108)], fill=(214, 48, 46))
        for i in range(6):
            gy = ry + 118 + int((18 + i * 16) * (0.45 + 0.55 * (t if step == 6 else 1)))
            gw = 10 + i * 5
            colour = (255, 186, 48) if i < 3 else (210, 216, 222)
            draw.ellipse((rx - gw, gy, rx + gw, gy + 16), fill=colour)
    return im


def draw_generic(objects: list[str], step: int, progress: float, size: tuple[int, int]) -> Image.Image:
    """Each step, one object is picked up and put to use. Earlier ones stay used."""
    w, h = size
    im = Image.new("RGB", size, WOOD)
    draw = ImageDraw.Draw(im)
    draw.rectangle((0, int(h * 0.78), w, h), fill=WOOD_DARK)
    colours = (BLUE, YELLOW, GREEN, (214, 84, 64), (120, 84, 196))
    names = objects[:4] or ["the tool"]
    t = max(0.0, min(1.0, progress))
    tray = (int(w * 0.28), int(h * 0.42), int(w * 0.72), int(h * 0.70))
    draw.rounded_rectangle(tray, 24, fill=(236, 228, 210), outline=INK, width=4)
    for index, name in enumerate(names):
        colour = colours[index % len(colours)]
        home_x = int(w * (0.16 + 0.22 * index))
        home_y = int(h * 0.28)
        used = step > index + 1
        active = step == index + 1
        if used:
            x = tray[0] + 36 + index * 70
            y = (tray[1] + tray[3]) // 2
        elif active:
            x = int(home_x + (((tray[0] + tray[2]) // 2) - home_x) * t)
            y = int(home_y - 50 * (1.0 - t))
        else:
            x, y = home_x, home_y
        draw.rounded_rectangle((x - 36, y - 28, x + 36, y + 28), 12, fill=colour, outline=INK, width=3)
        if active:
            label = name if len(name) < 22 else name[:19] + "..."
            draw.text((max(16, x - 80), min(h - 36, y + 40)), label, fill=INK)
    return im


def action_panel(
    episode_id: str,
    objects: list[str],
    step: int,
    progress: float,
    size: tuple[int, int],
) -> Image.Image:
    blob = " ".join(objects).lower() + " " + (episode_id or "")
    if episode_id == "shapes_all_around_us":
        return draw_shapes(step, progress, size)
    if "rocket" in (episode_id or ""):
        return draw_rocket(step, progress, size)
    if "paint" in blob and ("plate" in blob or "mix" in blob or "colour" in blob or "color" in blob):
        return draw_colour(step, progress, size)
    return draw_generic(objects, step, progress, size)
