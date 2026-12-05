"""Topic pictures for each spoken line: NASA / Wikimedia first, drawn icon if not.

Images are cached under assets/topic and .cache/topic. CC-BY credits are
collected so the upload description can name the source.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from pipeline.config import FONT_BOLD, ROOT

CACHE_REPO = ROOT / "assets" / "topic"
CACHE_LOCAL = ROOT / ".cache" / "topic"
CREDITS_FILE = CACHE_REPO / "credits.json"
UA = "GoGoSmartKids/1.0 (https://www.youtube.com/@gogosmartkids; educational classroom videos)"
TIMEOUT = 12
MAX_EDGE = 800

# license short names we may use. CC-BY-SA and NC are skipped on purpose.
_ALLOWED_LIC = {
    "pd", "public domain", "public-domain", "cc0", "cc0 1.0", "cc0-1.0",
    "cc by", "cc-by", "cc by 2.0", "cc-by-2.0", "cc by 2.5", "cc-by-2.5",
    "cc by 3.0", "cc-by-3.0", "cc by 4.0", "cc-by-4.0",
    "cc by 1.0", "cc-by-1.0", "nasa", "pd-nasa", "pd-usgov", "pd-usgov-nasa",
    "pd-us", "us government", "work of the united states government",
}

# slug -> (label, aliases, search phrases, optional NASA id)
# Longer / more specific aliases are matched first.
TERMS: list[tuple[str, str, tuple[str, ...], tuple[str, ...], str]] = [
    ("newtons-cannon", "Newton's Cannon", ("newton's cannon", "newtons cannon", "cannonball", "cannon on a very tall", "isaac newton imagined a cannon"), ("newton cannonball earth orbit diagram", "Newton's cannon"), ""),
    ("space-station", "Space Station", ("international space station", "space station", "astronauts", "astronaut", "satellites", "they look weightless"), ("international space station over earth", "ISS flyaround"), "STS116-301-028"),
    ("solar-system", "Solar System", ("solar system", "planets fall", "the planets", "all planets", "planets close", "planets far", "planets are", "planets move"), ("solar system planets nasa", "Solar System"), "PIA03153"),
    ("sideways-speed", "Sideways Speed", ("sideways speed", "throw a ball", "lands on the ground", "lands farther", "moving sideways"), ("",), ""),
    ("mercury", "Mercury", ("mercury",), ("mercury planet messenger nasa", "Mercury planet"), "PIA11245"),
    ("venus", "Venus", ("venus",), ("venus planet nasa", "Venus planet"), "PIA00271"),
    ("earth", "Earth", ("earth",), ("earth western hemisphere nasa", "The Earth seen from Apollo 17"), "as17-148-22727"),
    ("mars", "Mars", ("mars",), ("mars planet nasa", "Mars planet"), "PIA04591"),
    ("jupiter", "Jupiter", ("jupiter",), ("jupiter planet nasa juno", "Jupiter planet"), "PIA22946"),
    ("saturn", "Saturn", ("saturn",), ("saturn planet cassini nasa", "Saturn planet"), "PIA17172"),
    ("uranus", "Uranus", ("uranus",), ("uranus planet voyager nasa", "Uranus planet"), "PIA18182"),
    ("neptune", "Neptune", ("neptune",), ("neptune planet voyager nasa", "Neptune planet"), "PIA01492"),
    ("moon", "The Moon", ("the moon", "moon "), ("moon crater nasa lro", "Full Moon"), "PIA00405"),
    ("sun", "The Sun", ("the sun", "sun's", " sun ", "sun."), ("sun solar dynamics observatory nasa", "The Sun"), "GSFC_20171208_Archive_e000790"),
    ("ellipse", "Ellipse Orbit", ("ellipses", "ellipse", "stretched circles", "kepler"), ("kepler ellipse orbit diagram", "Kepler orbit ellipse"), ""),
    ("orbit", "An Orbit", ("an orbit", "orbit is", "in orbit", "stay in orbit", "earth's orbit", "around the sun", "around earth", "falling around", "falling toward", "spiral inward", "curved path", "keep missing"), ("planet orbit sun diagram", "orbit around the sun"), ""),
    ("gravity", "Gravity", ("gravity", "stronger pull", "weaker pull", "mass pulls"), ("gravity mass attraction diagram",), ""),
    ("rocket", "A Rocket", ("rocket", "rockets"), ("nasa rocket launch", "Saturn V launch"), "6864722"),
    ("apple", "Newton's Apple", ("apple",), ("apple fruit", "apple"), ""),
    ("ball-string", "Ball on a String", ("ball on a string", "soft ball", "the string is like", "swing a soft"), ("",), ""),
    ("heart", "The Heart", ("heart",), ("human heart anatomy nasa no", "Heart"), ""),
    ("lightning", "Lightning", ("lightning",), ("lightning strike nasa", "Lightning"), ""),
    ("magnet", "A Magnet", ("magnet", "magnetic"), ("bar magnet iron filings", "Magnet"), ""),
    ("leaf", "A Leaf", ("photosynthesis", "leaf", "chlorophyll"), ("leaf photosynthesis", "Leaf"), ""),
    ("circuit", "A Circuit", ("circuit", "electric current"), ("simple electric circuit", "Circuit"), ""),
    ("binary", "Binary", ("binary", "ones and zeros", "bit "), ("binary code bits",), ""),
    ("atom", "An Atom", ("atom", "electron"), ("atom model",), ""),
    ("cell", "A Cell", ("cell membrane", "a cell", "cells "), ("animal cell diagram",), ""),
]

# Teaching diagrams are drawn, not searched: Commons queries for these go badly wrong.
DRAW_ONLY = {
    "newtons-cannon", "sideways-speed", "gravity", "ball-string",
    "orbit", "ellipse", "apple",
    # NASA "Heart of Darkness" (craters) is a false match for a body-science heart.
    "heart",
    # Title-only NASA/Commons hits that do not show the classroom topic:
    # "Home Plate" (Mars rock), "Daphnis Waves" (Saturn rings), "Lunar Flashlight"
    # (a spacecraft), "Lightning in Blue" (Jupiter clouds), "Eyes on Xanadu", etc.
    "plate", "wave", "flashlight", "season", "star", "clock", "calendar",
    "mountain", "sky", "rainbow", "eye", "glass", "sunset", "ear", "spoon",
    "bell", "coin", "desk", "comb", "paper", "water", "wing", "bottle",
    "leaf", "magnet", "lightning", "atom", "stadium", "drum",
}

_ALIAS_INDEX: list[tuple[str, str, str]] = []
_TERM = {row[0]: row for row in TERMS}
for slug, label, aliases, _searches, _nid in TERMS:
    for alias in aliases:
        _ALIAS_INDEX.append((alias, slug, label))
_ALIAS_INDEX.sort(key=lambda row: len(row[0]), reverse=True)

_STOP = {
    "today", "question", "everyone", "welcome", "great", "exactly", "because",
    "something", "already", "together", "beautifully", "perfect", "summary",
    "subscribe", "thanks", "learning", "everyone", "scientists", "centuries",
}

_credits_run: list[dict] = []


def reset_credits() -> None:
    _credits_run.clear()


def collected_credits() -> list[dict]:
    # unique by slug, keep first
    seen = set()
    out = []
    for row in _credits_run:
        if row.get("slug") in seen:
            continue
        seen.add(row.get("slug"))
        out.append(row)
    return out


def credits_paragraph(rows: list[dict] | None = None) -> str:
    rows = rows if rows is not None else collected_credits()
    if not rows:
        return ""
    bits = []
    for row in rows:
        if row.get("kind") == "drawn":
            continue
        lic = row.get("license") or "public domain"
        author = row.get("author") or row.get("source") or "NASA"
        title = row.get("title") or row.get("slug")
        url = row.get("page") or row.get("url") or ""
        line = f"{title} — {author} ({lic})"
        if url:
            line += f" {url}"
        bits.append(line)
    if not bits:
        return ""
    return "Image credits: " + "; ".join(bits) + "."


_SPECIFIC = {
    "mercury", "venus", "earth", "mars", "jupiter", "saturn", "uranus", "neptune",
    "sun", "moon", "space-station", "rocket", "apple", "heart", "lightning",
    "magnet", "leaf", "newtons-cannon", "ellipse", "ball-string", "atom", "cell",
    "circuit", "binary",
}


def _priority(slug: str, alias: str) -> tuple[int, int]:
    # Higher is better: named objects beat generic phrases; longer aliases beat short ones.
    base = 80 if slug in _SPECIFIC else 40
    return (base, len(alias))


def keyword_for_line(line: dict, *, previous: str | None = None, theme: str = "", title: str = "") -> str | None:
    """Return a topic slug for this line. Honour an authored visual/keyword field first."""
    explicit = (line.get("visual") or line.get("keyword") or line.get("image") or "").strip().lower()
    if explicit:
        slug = _slugify(explicit)
        if slug in _TERM:
            return slug
        return slug
    text = " ".join(
        part for part in (
            (line.get("point") or ""),
            (line.get("text") or ""),
            (line.get("caption") or ""),
        ) if part
    )
    blob = f" {text.lower()} "
    found = _best_match(blob)
    if found:
        return found
    if previous:
        return previous
    theme = (theme or "").lower()
    if theme == "space":
        return "solar-system"
    if theme in ("lab", "nature", "body", "tech", "code", "board", "quiz"):
        return theme
    found = _best_match(f" {title.lower()} ")
    if found:
        return found
    return None


def _best_match(blob: str) -> str | None:
    best = None
    best_key = (-1, -1)
    for alias, slug, _label in _ALIAS_INDEX:
        needle = alias.lower().strip()
        if not needle:
            continue
        if _alias_in(blob, needle):
            key = _priority(slug, needle)
            if key > best_key:
                best_key = key
                best = slug
    return best


def _alias_in(blob: str, alias: str) -> bool:
    if not alias:
        return False
    if alias.startswith(" ") or alias.endswith(" "):
        return alias in blob
    pattern = r"(?<![a-z0-9])" + re.escape(alias) + r"(?:'s)?s?\b"
    return re.search(pattern, blob) is not None


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "topic"


def label_for(slug: str) -> str:
    if slug in _TERM:
        return _TERM[slug][1]
    return slug.replace("-", " ").title()


def _cache_dir() -> Path:
    for path in (CACHE_REPO, CACHE_LOCAL):
        path.mkdir(parents=True, exist_ok=True)
    return CACHE_REPO


def cached_path(slug: str) -> Path | None:
    for folder in (CACHE_REPO, CACHE_LOCAL):
        for ext in (".jpg", ".jpeg", ".png"):
            path = folder / f"{slug}{ext}"
            if path.is_file() and path.stat().st_size > 800:
                return path
    return None


def _load_credit_store() -> dict:
    if CREDITS_FILE.is_file():
        try:
            return json.loads(CREDITS_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
    return {}


def _save_credit(slug: str, row: dict) -> None:
    store = _load_credit_store()
    store[slug] = row
    _cache_dir()
    CREDITS_FILE.write_text(json.dumps(store, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _note(slug: str, row: dict) -> None:
    item = {"slug": slug, **row}
    _credits_run.append(item)


def resolve_image(slug: str, *, allow_net: bool = True) -> tuple[Image.Image, dict]:
    """Return a RGB image and a credit row. Always succeeds (drawn fallback)."""
    slug = _slugify(slug)
    path = cached_path(slug)
    store = _load_credit_store()
    if slug in DRAW_ONLY:
        allow_net = False
        # Ignore a leftover photo cache. NASA/Wikimedia titles can false-match
        # (for example PIA14389 "Heart of Darkness" for the slug "heart").
        if (store.get(slug) or {}).get("kind") != "drawn":
            path = None
    if path is not None:
        credit = dict(store.get(slug) or {"source": "cache", "license": "public domain", "kind": "cached"})
        _note(slug, credit)
        return Image.open(path).convert("RGB"), credit
    credit = None
    if slug in DRAW_ONLY:
        allow_net = False
    if allow_net:
        try:
            image, credit = _fetch(slug)
            if image is not None:
                dest = _cache_dir() / f"{slug}.jpg"
                _save_jpeg(image, dest)
                row = {"kind": "photo", **credit}
                _save_credit(slug, row)
                _note(slug, row)
                return image, row
        except Exception as exc:  # noqa: BLE001
            print(f"topic image fetch failed for {slug}: {type(exc).__name__}", flush=True)
    image = draw_icon(slug)
    dest = _cache_dir() / f"{slug}.jpg"
    _save_jpeg(image, dest)
    row = {"kind": "drawn", "source": "GoGo Smart Kids", "license": "original", "title": label_for(slug)}
    _note(slug, row)
    return image, row


def prefetch_for_lines(lines: list[dict], *, theme: str = "", title: str = "", allow_net: bool = True) -> dict[str, Path]:
    """Resolve every unique keyword once, before a render loop."""
    reset_credits()
    prev = None
    paths: dict[str, Path] = {}
    for line in lines:
        slug = keyword_for_line(line, previous=prev, theme=theme, title=title)
        prev = slug or prev
        if not slug or slug in paths:
            continue
        image, _credit = resolve_image(slug, allow_net=allow_net)
        path = cached_path(slug)
        if path is None:
            path = CACHE_LOCAL / f"{slug}.jpg"
            _save_jpeg(image, path)
        paths[slug] = path
    return paths


def _save_jpeg(image: Image.Image, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    im = image.convert("RGB")
    w, h = im.size
    scale = min(1.0, MAX_EDGE / max(w, h))
    if scale < 0.999:
        im = im.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
    im.save(dest, "JPEG", quality=86, optimize=True)


def _fetch(slug: str) -> tuple[Image.Image | None, dict]:
    term = _TERM.get(slug)
    searches: list[str] = []
    nasa_id = ""
    if term:
        searches = [s for s in term[3] if s]
        nasa_id = term[4]
    if not searches:
        searches = [slug.replace("-", " ")]
    if nasa_id:
        image, credit = _nasa_id(nasa_id, slug)
        if image is not None:
            return image, credit
    for query in searches:
        image, credit = _nasa_search(query, slug)
        if image is not None:
            return image, credit
        image, credit = _wiki_search(query, slug)
        if image is not None:
            return image, credit
    return None, {}


def _open(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return resp.read()


def _nasa_id(nasa_id: str, slug: str) -> tuple[Image.Image | None, dict]:
    try:
        try:
            raw = _open(f"https://images-api.nasa.gov/asset/{urllib.parse.quote(nasa_id)}")
        except urllib.error.HTTPError as exc:
            if getattr(exc, "code", None) == 404 and nasa_id != nasa_id.lower():
                raw = _open(f"https://images-api.nasa.gov/asset/{urllib.parse.quote(nasa_id.lower())}")
                nasa_id = nasa_id.lower()
            else:
                raise
        data = json.loads(raw.decode("utf-8", "replace"))
        hrefs = [item.get("href") or "" for item in (data.get("collection") or {}).get("items") or []]
        # prefer a mid-size jpg, not the huge orig or tiny thumb
        jpgs = [h for h in hrefs if re.search(r"\.(jpg|jpeg)$", h, re.I) and "thumb" not in h.lower()]
        if not jpgs:
            jpgs = [h for h in hrefs if re.search(r"\.(jpg|jpeg|png)$", h, re.I)]
        # medium typically contains ~orig or ~medium
        preferred = [h for h in jpgs if re.search(r"medium|small|~medium", h, re.I)] or jpgs
        if not preferred:
            return None, {}
        # shortest path often mid-size; skip extremely long orig names last
        preferred.sort(key=lambda h: (0 if "medium" in h.lower() else 1, len(h)))
        image = _download_image(preferred[0])
        if image is None:
            return None, {}
        return image, {
            "source": "NASA",
            "license": "public domain",
            "author": "NASA",
            "title": label_for(slug),
            "nasa_id": nasa_id,
            "url": preferred[0].split("?")[0],
            "page": f"https://images.nasa.gov/details/{nasa_id}",
        }
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError, ValueError):
        return None, {}


def _nasa_search(query: str, slug: str) -> tuple[Image.Image | None, dict]:
    if not query.strip():
        return None, {}
    url = "https://images-api.nasa.gov/search?" + urllib.parse.urlencode({
        "q": query, "media_type": "image", "page_size": 5,
    })
    try:
        data = json.loads(_open(url).decode("utf-8", "replace"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError, ValueError):
        return None, {}
    skip = re.compile(
        r"spectrum|graph|plot|logo|chart|infographic|waveform|schematic|"
        r"briefing|portrait|crew-|crew of|members of|mission patch|controllers|"
        r"conference|artist's concept|press kit|badge",
        re.I,
    )
    needle = re.findall(r"[a-z0-9]{3,}", (slug + " " + query).lower())
    for item in (data.get("collection") or {}).get("items") or []:
        meta = (item.get("data") or [{}])[0]
        title = meta.get("title") or ""
        nasa_id = meta.get("nasa_id") or ""
        if skip.search(title):
            continue
        # weak title match: at least one distinctive word
        title_l = title.lower()
        if needle and not any(w in title_l or w in (nasa_id or "").lower() for w in needle if w not in {"the", "and", "for", "nasa"}):
            continue
        if not nasa_id:
            continue
        image, credit = _nasa_id(nasa_id, slug)
        if image is not None:
            credit["title"] = title or credit.get("title")
            return image, credit
    return None, {}


def _wiki_search(query: str, slug: str) -> tuple[Image.Image | None, dict]:
    if not query.strip():
        return None, {}
    qs = urllib.parse.urlencode({
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrsearch": query,
        "gsrnamespace": "6",
        "gsrlimit": "8",
        "prop": "imageinfo",
        "iiprop": "url|extmetadata|size|mime",
        "iiurlwidth": "800",
    })
    try:
        data = json.loads(_open("https://commons.wikimedia.org/w/api.php?" + qs).decode("utf-8", "replace"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError, ValueError):
        return None, {}
    pages = list(((data.get("query") or {}).get("pages") or {}).values())
    pages.sort(key=lambda p: int((p.get("imageinfo") or [{}])[0].get("size") or 0), reverse=True)
    skip = re.compile(
        r"portrait|governor|cat|dog|kitten|times square|person|people|selfie|"
        r"logo|flag of|coat of arms|map of|histogram|screenshot|chart of|"
        r"coordinates|spectrum|waveform|autograph",
        re.I,
    )
    words = [w for w in re.findall(r"[a-z0-9]+", (slug + " " + query).lower()) if len(w) > 2 and w not in {"the", "and", "for", "nasa"}]
    for page in pages:
        title = page.get("title") or ""
        if skip.search(title):
            continue
        if words and not any(w in title.lower() for w in words):
            continue
        info = (page.get("imageinfo") or [None])[0]
        if not info:
            continue
        mime = (info.get("mime") or "").lower()
        if mime not in ("image/jpeg", "image/png", "image/webp"):
            continue
        meta = info.get("extmetadata") or {}
        lic_raw = _meta_val(meta, "LicenseShortName") or _meta_val(meta, "License") or ""
        if not _license_ok(lic_raw, meta):
            continue
        url = info.get("thumburl") or info.get("url")
        if not url:
            continue
        image = _download_image(url)
        if image is None:
            continue
        author = _clean_html(_meta_val(meta, "Artist") or _meta_val(meta, "Credit") or "Wikimedia Commons")
        page_url = info.get("descriptionurl") or info.get("url") or ""
        title = page.get("title") or label_for(slug)
        title = re.sub(r"^File:", "", title).rsplit(".", 1)[0]
        return image, {
            "source": "Wikimedia Commons",
            "license": _norm_lic(lic_raw),
            "author": author[:120],
            "title": title[:160],
            "url": (info.get("url") or url).split("?")[0],
            "page": page_url,
        }
    return None, {}


def _meta_val(meta: dict, key: str) -> str:
    row = meta.get(key) or {}
    if isinstance(row, dict):
        return str(row.get("value") or "").strip()
    return str(row).strip()


def _clean_html(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _norm_lic(text: str) -> str:
    t = re.sub(r"\s+", " ", (text or "").strip())
    return t or "public domain"


def _license_ok(short: str, meta: dict | None = None) -> bool:
    blob = " ".join(
        part for part in (
            short,
            _meta_val(meta or {}, "License"),
            _meta_val(meta or {}, "UsageTerms"),
            _meta_val(meta or {}, "Copyrighted"),
        ) if part
    ).lower()
    if "by-sa" in blob or "by sa" in blob or "sharealike" in blob or "noncommercial" in blob or "nc " in blob or "-nc" in blob:
        return False
    compact = blob.replace("_", " ").replace("  ", " ")
    if "public domain" in compact or compact.strip() in ("pd",) or "cc0" in compact:
        return True
    if re.search(r"\bcc(?:\s|-)by(?:\s|-|$|\d)", compact) and "sa" not in compact and "nc" not in compact:
        return True
    key = compact.replace("license:", "").strip()
    return key in _ALLOWED_LIC


def _download_image(url: str) -> Image.Image | None:
    if url.startswith("http://"):
        url = "https://" + url[len("http://"):]
    try:
        raw = _open(url)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return None
    try:
        from io import BytesIO
        im = Image.open(BytesIO(raw))
        im.load()
        if im.mode in ("RGBA", "LA"):
            bg = Image.new("RGB", im.size, (12, 16, 28))
            bg.paste(im, mask=im.split()[-1])
            return bg
        return im.convert("RGB")
    except OSError:
        return None


def draw_icon(slug: str, size: tuple[int, int] = (800, 600)) -> Image.Image:
    """A simple, readable classroom diagram when no photo is available."""
    w, h = size
    im = Image.new("RGB", size, (12, 18, 36))
    d = ImageDraw.Draw(im)
    # starry or paper backdrop
    if slug in {"sun", "earth", "moon", "mercury", "venus", "mars", "jupiter", "saturn", "uranus", "neptune", "solar-system", "orbit", "ellipse", "space-station", "rocket"}:
        d.rectangle((0, 0, w, h), fill=(8, 12, 28))
        for i, (x, y, r) in enumerate(((40, 40, 2), (120, 80, 1), (200, 30, 2), (300, 90, 1), (420, 50, 2), (520, 120, 1), (620, 40, 2), (700, 100, 1), (760, 60, 2), (80, 200, 1), (160, 500, 2), (680, 480, 1), (740, 300, 2), (40, 400, 1))):
            d.ellipse((x, y, x + r * 2, y + r * 2), fill=(230, 230, 245))
    else:
        d.rectangle((0, 0, w, h), fill=(236, 230, 214))

    cx, cy = w // 2, h // 2 - 10

    def circle(x, y, r, fill, outline=(255, 255, 255), width=3):
        d.ellipse((x - r, y - r, x + r, y + r), fill=fill, outline=outline, width=width)

    if slug == "sun":
        circle(cx, cy, 110, (255, 200, 40), (255, 230, 120), 6)
        for i in range(12):
            import math
            a = i / 12 * 3.1416 * 2
            d.line((cx + 130 * np.cos(a), cy + 130 * np.sin(a), cx + 170 * np.cos(a), cy + 170 * np.sin(a)), fill=(255, 180, 30), width=8)
    elif slug == "earth":
        circle(cx, cy, 120, (40, 90, 180), (200, 220, 255), 4)
        d.polygon([(cx - 40, cy - 20), (cx + 10, cy - 50), (cx + 50, cy - 10), (cx + 20, cy + 20), (cx - 30, cy + 10)], fill=(40, 150, 80))
        d.polygon([(cx - 80, cy + 40), (cx - 20, cy + 70), (cx - 70, cy + 80)], fill=(230, 230, 240))
    elif slug == "moon":
        circle(cx, cy, 110, (200, 200, 205), (240, 240, 245), 3)
        for ox, oy, r in ((-30, -20, 22), (40, 10, 16), (10, 50, 12), (-50, 40, 10)):
            circle(cx + ox, cy + oy, r, (170, 170, 175), (160, 160, 165), 1)
    elif slug == "mercury":
        circle(cx, cy, 80, (150, 140, 130), (200, 190, 180), 3)
    elif slug == "venus":
        circle(cx, cy, 100, (210, 170, 90), (230, 200, 140), 3)
    elif slug == "mars":
        circle(cx, cy, 90, (180, 70, 40), (220, 140, 100), 3)
        d.ellipse((cx - 20, cy - 70, cx + 8, cy - 46), fill=(230, 230, 235))
    elif slug == "jupiter":
        circle(cx, cy, 140, (210, 160, 110), (230, 200, 160), 3)
        for i, col in enumerate(((200, 130, 80), (230, 200, 160), (180, 100, 70))):
            y = cy - 70 + i * 40
            d.rectangle((cx - 130, y, cx + 130, y + 18), fill=col)
        circle(cx + 40, cy + 20, 22, (160, 70, 50), (140, 60, 40), 1)
    elif slug == "saturn":
        circle(cx, cy, 90, (220, 200, 140), (240, 220, 170), 3)
        d.ellipse((cx - 170, cy - 30, cx + 170, cy + 30), outline=(230, 210, 150), width=10)
    elif slug == "uranus":
        circle(cx, cy, 95, (120, 200, 210), (180, 230, 235), 3)
    elif slug == "neptune":
        circle(cx, cy, 95, (40, 80, 190), (120, 160, 230), 3)
        d.polygon([(cx - 20, cy), (cx + 50, cy - 20), (cx + 20, cy + 10)], fill=(80, 130, 220))
    elif slug == "solar-system":
        circle(cx, cy, 28, (255, 200, 40), (255, 230, 120), 3)
        for i, (rx, ry, pr, col) in enumerate((
            (70, 50, 6, (160, 150, 140)),
            (110, 78, 9, (40, 90, 180)),
            (160, 110, 8, (180, 70, 40)),
            (220, 150, 16, (210, 160, 110)),
        )):
            d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), outline=(80, 90, 120), width=2)
            # planet at a fixed angle
            import math
            a = 0.6 + i * 0.7
            circle(int(cx + rx * np.cos(a)), int(cy + ry * np.sin(a)), pr, col, col, 1)
    elif slug in {"orbit", "ellipse"}:
        d.ellipse((cx - 220, cy - 130, cx + 220, cy + 130), outline=(180, 200, 230), width=6)
        circle(cx - 80, cy, 28, (255, 200, 40), (255, 230, 120), 3)
        # planet
        circle(cx + 200, cy, 18, (40, 90, 180), (200, 220, 255), 2)
        d.line((cx + 200, cy, cx + 200 + 40, cy - 8), fill=(255, 220, 80), width=4)
    elif slug == "gravity":
        circle(cx - 140, cy, 70, (255, 200, 40), (255, 230, 120), 3)
        circle(cx + 160, cy, 36, (40, 90, 180), (200, 220, 255), 3)
        d.line((cx - 60, cy, cx + 110, cy), fill=(255, 230, 150), width=6)
        d.polygon([(cx + 110, cy - 14), (cx + 140, cy), (cx + 110, cy + 14)], fill=(255, 230, 150))
        d.line((cx + 120, cy - 40, cx - 50, cy - 40), fill=(140, 190, 255), width=5)
        d.polygon([(cx - 50, cy - 52), (cx - 80, cy - 40), (cx - 50, cy - 28)], fill=(140, 190, 255))
    elif slug == "newtons-cannon":
        # earth curve + mountain + three paths
        d.ellipse((cx - 400, cy - 40, cx + 400, cy + 520), fill=(40, 110, 70), outline=(30, 80, 50), width=3)
        d.polygon([(cx - 180, cy + 80), (cx - 40, cy - 120), (cx + 20, cy + 90)], fill=(110, 90, 70))
        d.rectangle((cx - 55, cy - 130, cx - 25, cy - 100), fill=(60, 60, 70))
        for col, endx, endy in (((220, 80, 70), cx + 40, cy + 70), ((230, 180, 60), cx + 180, cy + 40), ((80, 200, 120), cx + 260, cy - 80)):
            d.arc((cx - 60, cy - 160, endx + 40, endy + 200), start=270, end=20, fill=col, width=6)
    elif slug == "sideways-speed":
        d.line((80, 480, 720, 480), fill=(80, 120, 80), width=10)
        d.ellipse((80, 200, 140, 260), fill=(220, 80, 70), outline=(40, 30, 30), width=3)
        d.line((140, 230, 500, 230), fill=(240, 200, 60), width=6)
        d.polygon([(500, 218), (540, 230), (500, 242)], fill=(240, 200, 60))
        d.arc((140, 230, 560, 500), start=270, end=0, fill=(240, 200, 60), width=5)
        d.ellipse((500, 430, 548, 478), fill=(220, 80, 70))
    elif slug == "space-station":
        d.rectangle((cx - 140, cy - 18, cx + 140, cy + 18), fill=(200, 205, 215), outline=(240, 240, 245), width=2)
        d.rectangle((cx - 20, cy - 40, cx + 20, cy + 40), fill=(180, 190, 200))
        d.rectangle((cx - 200, cy - 70, cx - 150, cy + 70), fill=(40, 80, 160))
        d.rectangle((cx + 150, cy - 70, cx + 200, cy + 70), fill=(40, 80, 160))
        circle(cx, cy, 16, (220, 80, 70), (255, 200, 180), 2)
    elif slug == "rocket":
        d.polygon([(cx, cy - 160), (cx - 40, cy - 40), (cx + 40, cy - 40)], fill=(240, 240, 245))
        d.rectangle((cx - 40, cy - 40, cx + 40, cy + 80), fill=(230, 230, 240), outline=(200, 200, 210), width=2)
        d.polygon([(cx - 40, cy + 40), (cx - 80, cy + 110), (cx - 40, cy + 80)], fill=(200, 60, 50))
        d.polygon([(cx + 40, cy + 40), (cx + 80, cy + 110), (cx + 40, cy + 80)], fill=(200, 60, 50))
        d.polygon([(cx - 24, cy + 80), (cx, cy + 160), (cx + 24, cy + 80)], fill=(255, 160, 40))
    elif slug == "ball-string":
        d.ellipse((cx + 80, cy - 140, cx + 160, cy - 60), fill=(220, 70, 60), outline=(80, 20, 20), width=3)
        d.line((cx + 120, cy - 60, cx - 20, cy + 80), fill=(220, 200, 160), width=6)
        d.ellipse((cx - 50, cy + 60, cx + 10, cy + 130), fill=(240, 200, 160))
    elif slug == "apple":
        circle(cx, cy + 10, 90, (200, 40, 40), (140, 20, 20), 3)
        d.polygon([(cx, cy - 80), (cx + 40, cy - 130), (cx + 10, cy - 70)], fill=(40, 130, 50))
        d.line((cx, cy - 80, cx, cy - 30), fill=(80, 50, 30), width=8)
    elif slug == "heart":
        d.polygon([(cx, cy + 110), (cx - 130, cy - 20), (cx - 50, cy - 110), (cx, cy - 40), (cx + 50, cy - 110), (cx + 130, cy - 20)], fill=(200, 40, 60), outline=(140, 20, 30), width=3)
    elif slug == "lightning":
        d.polygon([(cx - 10, cy - 160), (cx + 50, cy - 20), (cx + 10, cy - 20), (cx + 40, cy + 150), (cx - 50, cy - 10), (cx - 10, cy - 10)], fill=(255, 220, 60), outline=(255, 250, 180), width=2)
    elif slug == "magnet":
        d.rounded_rectangle((cx - 40, cy - 140, cx + 40, cy + 140), 20, fill=(200, 40, 40))
        d.rectangle((cx - 40, cy, cx + 40, cy + 140), fill=(60, 90, 200))
    elif slug == "leaf":
        d.ellipse((cx - 80, cy - 140, cx + 120, cy + 140), fill=(40, 140, 70), outline=(20, 90, 40), width=3)
        d.line((cx - 40, cy + 140, cx + 40, cy - 140), fill=(20, 80, 40), width=6)
    elif slug == "circuit":
        d.rectangle((cx - 160, cy - 80, cx + 160, cy + 80), outline=(30, 30, 30), width=8)
        d.rectangle((cx - 40, cy - 100, cx + 40, cy - 60), fill=(40, 40, 40))
        d.ellipse((cx + 130, cy - 16, cx + 190, cy + 44), outline=(30, 30, 30), width=6)
    elif slug == "binary":
        font = _font(96)
        d.text((cx - 180, cy - 60), "10110", font=font, fill=(30, 50, 90))
        d.text((cx - 140, cy + 40), "01101", font=font, fill=(30, 50, 90))
    elif slug == "atom":
        circle(cx, cy, 20, (255, 200, 40), (255, 230, 120), 3)
        for rx, ry in ((160, 60), (160, 60)):
            pass
        d.ellipse((cx - 160, cy - 60, cx + 160, cy + 60), outline=(120, 180, 255), width=5)
        d.ellipse((cx - 60, cy - 150, cx + 60, cy + 150), outline=(120, 180, 255), width=5)
        circle(cx + 150, cy, 12, (200, 80, 80), (255, 180, 180), 2)
    elif slug == "cell":
        d.ellipse((cx - 180, cy - 130, cx + 180, cy + 130), fill=(255, 210, 180), outline=(200, 120, 90), width=8)
        circle(cx - 20, cy, 40, (80, 80, 180), (40, 40, 120), 2)
    elif slug == "wave":
        d.line((80, cy, 720, cy), fill=(180, 190, 200), width=3)
        pts = []
        for x in range(80, 721, 8):
            y = cy + int(70 * np.sin((x - 80) / 80 * np.pi))
            pts.append((x, y))
        d.line(pts, fill=(30, 90, 170), width=8)
    elif slug == "plate":
        d.polygon([(cx - 200, cy + 40), (cx - 20, cy - 80), (cx + 40, cy + 20)], fill=(160, 110, 60), outline=(90, 60, 30), width=4)
        d.polygon([(cx + 30, cy - 30), (cx + 220, cy + 50), (cx + 20, cy + 90)], fill=(120, 80, 50), outline=(90, 60, 30), width=4)
        d.line((cx - 10, cy - 10, cx + 30, cy - 30), fill=(200, 60, 50), width=8)
    elif slug == "flashlight":
        d.rectangle((cx - 30, cy - 40, cx + 30, cy + 140), fill=(60, 60, 70), outline=(20, 20, 20), width=3)
        d.polygon([(cx - 30, cy - 40), (cx - 70, cy - 140), (cx + 70, cy - 140), (cx + 30, cy - 40)], fill=(255, 230, 120))
        d.rectangle((cx - 50, cy - 40, cx + 50, cy - 10), fill=(200, 200, 210))
    elif slug == "season":
        circle(cx - 40, cy, 90, (40, 90, 180), (200, 220, 255), 3)
        d.polygon([(cx - 70, cy - 20), (cx - 10, cy - 50), (cx + 20, cy - 5)], fill=(40, 150, 80))
        d.line((cx - 40, cy - 130, cx - 40, cy + 130), fill=(20, 20, 20), width=6)
        d.line((cx - 40, cy - 130, cx - 10, cy - 200), fill=(20, 20, 20), width=6)
        circle(cx + 200, cy - 80, 36, (255, 200, 40), (255, 230, 120), 3)
    elif slug == "star":
        import math
        pts = []
        for i in range(10):
            ang = -math.pi / 2 + i * math.pi / 5
            r = 120 if i % 2 == 0 else 50
            pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
        d.polygon(pts, fill=(255, 230, 120), outline=(255, 200, 40), width=3)
    elif slug == "clock":
        circle(cx, cy, 140, (250, 250, 245), (40, 40, 40), 8)
        d.line((cx, cy, cx, cy - 90), fill=(30, 30, 30), width=8)
        d.line((cx, cy, cx + 70, cy + 20), fill=(200, 40, 40), width=6)
        circle(cx, cy, 10, (30, 30, 30), (30, 30, 30), 1)
    elif slug == "calendar":
        d.rounded_rectangle((cx - 140, cy - 130, cx + 140, cy + 140), 16, fill=(250, 250, 248), outline=(40, 40, 40), width=4)
        d.rectangle((cx - 140, cy - 130, cx + 140, cy - 70), fill=(200, 50, 50))
        d.text((cx - 40, cy - 20), "21", fill=(30, 30, 30))
    elif slug == "mountain":
        d.polygon([(cx - 220, cy + 140), (cx - 60, cy - 120), (cx + 80, cy + 140)], fill=(110, 130, 90))
        d.polygon([(cx - 40, cy + 140), (cx + 80, cy - 40), (cx + 240, cy + 140)], fill=(80, 110, 70))
        d.polygon([(cx - 90, cy - 70), (cx - 60, cy - 120), (cx - 20, cy - 60)], fill=(240, 240, 245))
    elif slug == "sky":
        d.rectangle((0, 0, w, h), fill=(90, 170, 230))
        circle(cx + 180, cy - 80, 50, (255, 230, 80), (255, 250, 160), 3)
        d.ellipse((cx - 200, cy + 40, cx - 40, cy + 110), fill=(255, 255, 255))
        d.ellipse((cx - 140, cy + 10, cx + 20, cy + 90), fill=(255, 255, 255))
    elif slug == "rainbow":
        d.rectangle((0, 0, w, h), fill=(150, 200, 235))
        for i, col in enumerate(((220, 40, 40), (240, 140, 40), (240, 220, 50), (40, 160, 70), (40, 80, 200), (90, 40, 160))):
            r = 280 - i * 22
            d.arc((cx - r, cy - r + 80, cx + r, cy + r + 80), 200, 340, fill=col, width=16)
    elif slug == "sunset":
        d.rectangle((0, 0, w, cy + 40), fill=(230, 120, 50))
        d.rectangle((0, cy + 40, w, h), fill=(40, 70, 120))
        circle(cx, cy + 20, 90, (255, 200, 40), (255, 230, 100), 3)
    elif slug == "eye":
        d.ellipse((cx - 160, cy - 80, cx + 160, cy + 80), fill=(250, 250, 248), outline=(30, 30, 30), width=4)
        circle(cx, cy, 50, (60, 120, 180), (30, 30, 30), 3)
        circle(cx, cy, 20, (20, 20, 20), (20, 20, 20), 1)
    elif slug == "ear":
        d.ellipse((cx - 70, cy - 140, cx + 90, cy + 140), outline=(160, 110, 90), width=16)
        d.ellipse((cx - 20, cy - 40, cx + 50, cy + 50), outline=(160, 110, 90), width=10)
        d.arc((cx - 10, cy + 20, cx + 70, cy + 120), 200, 20, fill=(160, 110, 90), width=10)
    elif slug == "glass":
        d.polygon([(cx - 80, cy - 140), (cx + 80, cy - 140), (cx + 60, cy + 140), (cx - 60, cy + 140)], fill=(190, 220, 235, ), outline=(80, 110, 130), width=6)
        d.rectangle((cx - 90, cy + 140, cx + 90, cy + 160), fill=(180, 180, 180))
    elif slug == "spoon":
        d.ellipse((cx - 40, cy - 160, cx + 80, cy - 20), fill=(200, 200, 210), outline=(80, 80, 90), width=4)
        d.rectangle((cx + 10, cy - 30, cx + 40, cy + 180), fill=(200, 200, 210), outline=(80, 80, 90), width=3)
    elif slug == "bell":
        d.polygon([(cx - 90, cy - 20), (cx, cy - 140), (cx + 90, cy - 20)], fill=(210, 170, 40), outline=(120, 90, 20), width=4)
        d.chord((cx - 110, cy - 60, cx + 110, cy + 80), 0, 180, fill=(210, 170, 40), outline=(120, 90, 20), width=4)
        circle(cx, cy + 90, 14, (80, 60, 20), (80, 60, 20), 1)
    elif slug == "drum":
        d.ellipse((cx - 160, cy - 40, cx + 160, cy + 80), fill=(160, 80, 40), outline=(80, 40, 20), width=4)
        d.ellipse((cx - 160, cy - 100, cx + 160, cy - 20), fill=(240, 230, 210), outline=(80, 40, 20), width=4)
        d.line((cx - 160, cy - 40, cx - 160, cy + 40), fill=(80, 40, 20), width=4)
        d.line((cx + 160, cy - 40, cx + 160, cy + 40), fill=(80, 40, 20), width=4)
    elif slug == "coin":
        circle(cx, cy, 120, (210, 180, 70), (140, 110, 30), 8)
        circle(cx, cy, 90, (230, 200, 90), (140, 110, 30), 3)
    elif slug == "desk":
        d.rectangle((cx - 220, cy, cx + 220, cy + 30), fill=(150, 100, 50), outline=(80, 50, 20), width=3)
        d.rectangle((cx - 200, cy + 30, cx - 170, cy + 160), fill=(120, 80, 40))
        d.rectangle((cx + 170, cy + 30, cx + 200, cy + 160), fill=(120, 80, 40))
        d.rectangle((cx - 40, cy - 40, cx + 80, cy), fill=(240, 240, 240), outline=(80, 80, 80), width=2)
    elif slug == "comb":
        d.rectangle((cx - 160, cy - 40, cx + 160, cy), fill=(40, 40, 50), outline=(20, 20, 20), width=2)
        for x in range(cx - 140, cx + 150, 28):
            d.rectangle((x, cy, x + 12, cy + 130), fill=(40, 40, 50))
    elif slug == "paper":
        d.polygon([(cx - 110, cy - 150), (cx + 110, cy - 150), (cx + 110, cy + 150), (cx - 110, cy + 150)], fill=(250, 250, 245), outline=(80, 80, 80), width=3)
        for i in range(-80, 120, 36):
            d.line((cx - 80, cy + i, cx + 80, cy + i), fill=(180, 180, 180), width=3)
    elif slug == "water":
        d.polygon([(cx, cy - 140), (cx + 90, cy + 20), (cx + 40, cy + 140), (cx - 40, cy + 140), (cx - 90, cy + 20)], fill=(60, 140, 210), outline=(20, 80, 150), width=4)
    elif slug == "wing":
        d.polygon([(cx - 260, cy + 20), (cx - 40, cy - 40), (cx + 260, cy - 10), (cx + 200, cy + 50), (cx - 200, cy + 70)], fill=(220, 225, 230), outline=(80, 80, 90), width=4)
        d.line((cx - 40, cy - 40, cx + 180, cy + 30), fill=(120, 120, 130), width=3)
    elif slug == "bottle":
        d.rectangle((cx - 20, cy - 160, cx + 20, cy - 80), fill=(40, 140, 90), outline=(20, 80, 50), width=3)
        d.polygon([(cx - 20, cy - 80), (cx - 70, cy - 20), (cx - 70, cy + 150), (cx + 70, cy + 150), (cx + 70, cy - 20), (cx + 20, cy - 80)], fill=(40, 160, 100), outline=(20, 80, 50), width=3)
        d.rectangle((cx - 60, cy + 40, cx + 60, cy + 140), fill=(220, 80, 40))
    elif slug == "stadium":
        d.ellipse((cx - 220, cy - 130, cx + 220, cy + 130), fill=(40, 120, 70), outline=(80, 80, 80), width=8)
        d.ellipse((cx - 140, cy - 70, cx + 140, cy + 70), fill=(80, 150, 80), outline=(200, 200, 200), width=3)
    elif slug == "earthquake":
        d.polygon([(40, 420), (200, 180), (320, 300), (500, 80), (760, 420)], fill=(120, 140, 90))
        d.line((80, 400, 260, 220, 400, 360, 700, 140), fill=(180, 40, 40), width=10)
    else:
        circle(cx, cy, 90, (80, 140, 200), (200, 220, 255), 4)
    return im


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if FONT_BOLD.is_file():
        return ImageFont.truetype(str(FONT_BOLD), size)
    return ImageFont.load_default()


def topic_box(wide: bool, width: int, height: int) -> tuple[int, int, int, int]:
    """x, y, w, h for the floating topic card. Kept off faces and captions."""
    if wide:
        cw, ch = 500, 390
        x = width - cw - 36
        y = 28
        return x, y, cw, ch
    cw, ch = 300, 236
    x = width - cw - 20
    # Below the Shorts top UI (15%), above the side-character heads (~28%).
    y = int(height * 0.155)
    return x, y, cw, ch


def pop_alpha(now: float, started: float, duration: float = 0.40) -> tuple[float, float]:
    """Ease a card in: alpha and scale (0.86 -> 1.0)."""
    t = 0.0 if duration <= 0 else max(0.0, min(1.0, (now - started) / duration))
    t = t * t * (3.0 - 2.0 * t)
    return t, 0.86 + 0.14 * t


def paint_topic(
    frame: np.ndarray,
    image: Image.Image | np.ndarray | Path,
    *,
    wide: bool,
    label: str = "",
    alpha: float = 1.0,
    scale: float = 1.0,
) -> np.ndarray:
    """Composite a framed topic card. Does not draw over the caption band."""
    if alpha <= 0.02:
        return frame
    height, width = frame.shape[:2]
    x, y, cw, ch = topic_box(wide, width, height)
    if scale < 0.999:
        nw, nh = max(8, int(cw * scale)), max(8, int(ch * scale))
        x += (cw - nw) // 2
        y += (ch - nh) // 2
        cw, ch = nw, nh
    if isinstance(image, Path):
        photo = Image.open(image).convert("RGB")
    elif isinstance(image, np.ndarray):
        photo = Image.fromarray(image).convert("RGB")
    else:
        photo = image.convert("RGB")

    card = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    pen = ImageDraw.Draw(card)
    # drop shadow
    shadow = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((8, 10, cw - 2, ch - 2), 18, fill=(0, 0, 0, 140))
    card = Image.alpha_composite(card, shadow.filter(ImageFilter.GaussianBlur(radius=6)))
    # wooden frame + cream mat
    pen = ImageDraw.Draw(card)
    pen.rounded_rectangle((0, 0, cw - 10, ch - 12), 16, fill=(64, 42, 24, 255))
    pen.rounded_rectangle((6, 6, cw - 16, ch - 18), 12, fill=(236, 228, 210, 255))
    label_h = 44 if wide else 36
    inner = (14, 14, cw - 24, ch - 20 - label_h)
    iw, ih = max(8, inner[2] - inner[0]), max(8, inner[3] - inner[1])
    fitted = _cover(photo, (iw, ih))
    card.paste(fitted, (inner[0], inner[1]))
    if label:
        font = _font(22 if wide else 18)
        # shrink if needed
        probe = ImageDraw.Draw(card)
        text = label
        while font is not None and probe.textlength(text, font=font) > iw - 8 and len(text) > 3:
            text = text[:-2] + "…" if len(text) > 6 else text
            break
        tx = inner[0] + max(0, (iw - int(probe.textlength(text, font=font))) // 2)
        ty = inner[3] + (6 if wide else 4)
        pen.text((tx, ty), text, font=font, fill=(40, 28, 16, 255))

    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    layer.paste(card, (x, y), card)
    if alpha < 0.999:
        a = layer.split()[-1].point(lambda p, aa=alpha: int(p * aa))
        layer.putalpha(a)
    base = Image.fromarray(frame, "RGB").convert("RGBA")
    out = Image.alpha_composite(base, layer).convert("RGB")
    return np.array(out)


def _cover(im: Image.Image, size: tuple[int, int]) -> Image.Image:
    tw, th = size
    scale = max(tw / max(1, im.width), th / max(1, im.height))
    resized = im.resize((max(tw, int(im.width * scale)), max(th, int(im.height * scale))), Image.Resampling.LANCZOS)
    left = max(0, (resized.width - tw) // 2)
    top = max(0, (resized.height - th) // 2)
    return resized.crop((left, top, left + tw, top + th))
