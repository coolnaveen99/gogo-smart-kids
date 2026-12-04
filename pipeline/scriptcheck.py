"""Stop a lesson before any voice is generated if the script is not safe to say."""
from __future__ import annotations

import re

SPEAKERS = {"leela", "gobika", "gokul"}
RISKY = ("pour", "chemical", "heat", "flame", "cut ")
BANDS = {"little", "big", "both", "teen"}


class ScriptError(RuntimeError):
    """The lesson script failed a structural check."""


def validate_episode(ep: dict) -> None:
    """Required fields only. A missing title or a bad id stops the job."""
    errors: list[str] = []
    episode = str(ep.get("id") or "")
    if not re.fullmatch(r"[A-Za-z0-9_]+", episode):
        errors.append("id must be letters, numbers, or _")
    if not (ep.get("title_on_screen") or ep.get("title")):
        errors.append("missing title")
    if not ep.get("lines") and not ep.get("scenes"):
        errors.append("missing lines or scenes")
    band = ep.get("band")
    if band and band not in BANDS:
        errors.append("band must be little, big, both, or teen")
    if errors:
        raise ScriptError((episode or "episode") + ": " + "; ".join(errors))


def validate_script(ep: dict, *, short: bool = False) -> None:
    episode = str(ep.get("id") or "episode")
    lines = ep.get("lines") or []
    errors: list[str] = []
    if not lines:
        errors.append("no spoken lines")
    seen: set[str] = set()
    spoken: list[str] = []
    for index, line in enumerate(lines, 1):
        who = (line.get("who") or "").strip()
        text = (line.get("text") or "").strip()
        if who == "pause" and not text:
            continue
        if who not in SPEAKERS:
            errors.append(f"line {index}: speaker must be leela, gobika, or gokul")
        if short and line.get("scene") is None:
            errors.append(f"line {index}: missing scene")
        if not text:
            errors.append(f"line {index}: empty line")
            continue
        if short and len(text.split()) > 22:
            errors.append(f"line {index}: more than 22 words")
        key = text.lower()
        if short and key in seen:
            errors.append(f"line {index}: repeated line")
        seen.add(key)
        spoken.append(text)
    blob = " ".join(spoken).lower()
    if any(word in blob for word in RISKY) and not any(word in blob for word in ("grown-up", "grown up", "adult")):
        errors.append("an experiment must say a grown-up is there")
    if errors:
        raise ScriptError(episode + ": " + "; ".join(errors))
