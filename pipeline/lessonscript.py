"""Step-by-step lesson script, spoken in the same order as the objects on screen.

The daily job has no image model. Photos live in assets/lessons. The script
is built from the episode's own title, object list, idea, and safety line,
so a colour lesson talks about the paint and the plate, not a repeated slogan.
"""
from __future__ import annotations

import re
from pathlib import Path

from pipeline.config import ROOT

LESSONS = ROOT / "assets" / "lessons"

# Topics whose scene prompt does not name the objects.
FALLBACK = {
    "count_more_less": ["two plates of grapes"],
    "rocket_lab_01": ["balloon on a string"],
    "rocket_lab_02": ["balloon", "paper nozzle"],
    "shapes_all_around_us": ["circle", "square", "triangle", "rectangle"],
}


def objects_of(ep: dict) -> list[str]:
    for scene in ep.get("scenes") or []:
        text = scene.get("still_prompt") or ""
        if "Set shows:" not in text:
            continue
        chunk = text.split("Set shows:", 1)[1]
        parts = [part.strip(" .") for part in chunk.split(",") if part.strip(" .")]
        if parts:
            return parts
    return list(FALLBACK.get(ep.get("id") or "", []))


def _bare(obj: str) -> str:
    text = obj.strip(" .")
    for prefix in ("a ", "an ", "the "):
        if text.lower().startswith(prefix):
            return text[len(prefix):]
    return text


def _join(items: list[str]) -> str:
    items = [_bare(item) for item in items if item.strip(" .")]
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return ", ".join(items[:-1]) + ", and " + items[-1]


def _pieces(text: str, limit: int = 16) -> list[str]:
    """Break a paragraph into caption-sized spoken lines."""
    raw = text.strip().rstrip(".")
    bits: list[str] = []
    for sentence in re.split(r"(?<=[.!?])\s+", raw):
        sentence = sentence.strip(" .")
        if not sentence:
            continue
        if len(sentence.split()) <= limit:
            bits.append(sentence)
            continue
        buf = ""
        for part in re.split(r"\s*[—;:]\s*|\s*,\s*", sentence):
            part = part.strip(" .")
            if not part:
                continue
            trial = f"{buf}, {part}".strip(", ") if buf else part
            if buf and len(trial.split()) > limit:
                bits.append(buf)
                buf = part
            else:
                buf = trial
        if buf:
            bits.append(buf)
    return bits or [raw]


def _open_line(ep: dict, title: str, idea: str) -> str:
    """Name the lesson in the first sentence. A long hello is what viewers swipe past."""
    own = ""
    for line in ep.get("lines") or []:
        text = (line.get("text") or "").strip()
        if text:
            own = text
            break
    bare = own.split("!", 1)[1].strip() if own.lower().startswith("hello!") else own
    bare = bare.rstrip(".!? ").strip()
    if own and len(own.split()) <= 16 and bare and bare.lower() not in idea.lower():
        return own if own[-1] in ".!?" else own + "."
    return f"Watch. {title}."


def _real_check(ep: dict) -> list[dict]:
    """Use a written choice question. Skip the copied 'yes, or no?' that is always yes."""
    lines = ep.get("lines") or []
    found: list[dict] = []
    for index, line in enumerate(lines):
        text = (line.get("text") or "").strip()
        low = text.lower()
        if index == 0 or "?" not in text or "yes, or no" in low or "yes or no" in low:
            continue
        if len(text.split()) > 22:
            continue
        out = [{"who": line.get("who") or "leela", "text": text, "scene": 7}]
        for nxt in lines[index + 1:index + 3]:
            follow = (nxt.get("text") or "").strip()
            if not follow or follow.lower().startswith("next time") or len(follow.split()) > 18:
                break
            if follow[-1] not in ".!?":
                follow += "."
            out.append({"who": nxt.get("who") or "gokul", "text": follow, "scene": 7})
        if "which is right" in low:
            return out
        if not found:
            found = out
    return found


def _colour_steps() -> list[dict]:
    """Hands, bottle, pour, then the colour that appears. Not a list of names."""
    return [
        {"who": "gobika", "text": "Step 1. I take the blue bottle in my hand.", "scene": 2, "act": 1},
        {"who": "gobika", "text": "I tip it and pour the blue into the empty plate.", "scene": 3, "act": 2},
        {"who": "leela", "text": "Step 2. I take the yellow bottle beside it.", "scene": 4, "act": 3},
        {"who": "leela", "text": "I pour the yellow onto the blue.", "scene": 5, "act": 4},
        {"who": "gokul", "text": "Look. The plate turned green.", "scene": 6, "act": 5},
    ]


def _act_for(ep: dict, scene: int) -> int:
    """The picture step is the scene being spoken, so the action matches the line."""
    if "rocket" in str(ep.get("id") or ""):
        return min(max(scene, 1), 7)
    return min(max(scene, 1), 6)


def _keep_authored(ep: dict) -> list[dict] | None:
    """The written lesson, when every line fits a caption. The picture uses its scene."""
    authored = []
    for line in ep.get("lines") or []:
        text = (line.get("text") or "").strip()
        if not text:
            continue
        if len(text.split()) > 22:
            return None
        if text[-1] not in ".!?":
            text += "."
        scene = int(line.get("scene") or 1)
        authored.append({
            "who": line.get("who") or "leela",
            "text": text,
            "scene": scene,
            "act": _act_for(ep, scene),
        })
    if len(authored) < 4:
        return None
    return authored


def _step_sentence(obj: str, index: int) -> str:
    """One line that says which hand, which object, and what changes."""
    name = _bare(obj)
    low = name.lower()
    if any(word in low for word in ("bottle", "paint", "ink", "water")):
        action = f"I take the {name} and pour it in slowly"
    elif "paper" in low:
        action = f"I lay the {name} flat and hold it still"
    elif any(word in low for word in ("rocket", "balloon")):
        action = f"I hold the {name} up, then I let it go"
    elif any(word in low for word in ("circle", "square", "triangle", "shape")):
        action = f"I trace the {name} slowly with my finger"
    else:
        action = f"I hold the {name} up close and turn it"
    line = f"Step {index + 1}. {action}."
    if len(line.split()) > 22:
        line = f"Step {index + 1}. I use the {name} slowly."
    return line


def _doing_lines(objs: list[str]) -> list[dict]:
    speakers = ("gobika", "leela", "gokul", "gobika")
    lines = []
    for index, obj in enumerate(objs[:4]):
        lines.append({
            "who": speakers[index],
            "text": _step_sentence(obj, index),
            "scene": min(index + 2, 6),
            "act": index + 1,
        })
    return lines


def _is_colour_mix(ep: dict, objs: list[str]) -> bool:
    blob = " ".join(objs).lower() + " " + str(ep.get("id") or "")
    return "paint" in blob and ("plate" in blob or "mix" in blob or "colour" in blob or "color" in blob)


def precise_lines(ep: dict) -> list[dict]:
    """Use the episode's own lines unless it is a topic with scene objects."""
    if not ep.get("scenes"):
        return list(ep.get("lines") or [])
    objs = objects_of(ep)
    if not _is_colour_mix(ep, objs):
        authored = _keep_authored(ep)
        if authored:
            return authored
    title = (ep.get("title_on_screen") or "today's lesson").strip().rstrip(".")
    idea = (ep.get("description") or title).strip().rstrip(".")
    safety = (ep.get("safety") or "").strip()
    nxt = (ep.get("next_spoken") or "").strip()
    lines = [{"who": "leela", "text": _open_line(ep, title, idea), "scene": 1}]
    if objs:
        lines.append({"who": "gobika", "text": f"Look closely. We have {_join(objs)}.", "scene": 1, "act": 0})
    if _is_colour_mix(ep, objs):
        lines.extend(_colour_steps())
    else:
        lines.extend(_doing_lines(objs))
    pieces = _pieces(idea)
    for index, piece in enumerate(pieces):
        lines.append({"who": ("leela", "gobika", "gokul")[index % 3], "text": f"{piece}.", "scene": 6})
    short = pieces[0]
    check = _real_check(ep)
    if check:
        lines.extend(check)
    else:
        lines.append({"who": "leela", "text": f"Say it with me. {short}.", "scene": 7})
    if safety:
        lines.append({"who": "leela", "text": safety if safety.endswith(".") else safety + ".", "scene": 8})
    if nxt:
        lines.append({"who": "gobika", "text": nxt if nxt.endswith(".") else nxt + ".", "scene": 8})
    return lines


def lesson_photo(episode_id: str) -> Path | None:
    path = LESSONS / f"{episode_id}.jpg"
    return path if path.is_file() else None


def prop_label(ep: dict, scene: int) -> str:
    objs = objects_of(ep)
    if objs and 2 <= scene <= 5:
        index = min(scene - 2, len(objs) - 1)
        return f"Step {index + 1}: {_bare(objs[index])}"
    if objs and scene <= 1:
        return _join(objs[:3])
    return (ep.get("title_on_screen") or "").strip()
