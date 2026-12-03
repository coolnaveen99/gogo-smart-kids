"""Stop a lesson before any voice is generated if the script is not safe to say."""
from __future__ import annotations

SPEAKERS = {"leela", "gobika", "gokul"}
RISKY = ("pour", "chemical", "heat", "flame", "cut ")


class ScriptError(RuntimeError):
    """The lesson script failed a structural check."""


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
