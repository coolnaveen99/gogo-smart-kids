"""One video-model shot per spoken line.

The realistic Shorts are not a chart pasted on a photo. One model makes the
whole frame: the child, the object in their hands, and the light. These
prompts ask for that shot.
"""
from __future__ import annotations

CAST = {
    "gobika": "Gobika, a young Indian girl with two pigtails and yellow bows, white shirt and blue skirt",
    "gokul": "Gokul, a young Indian boy with round glasses, white shirt and blue shorts",
    "leela": "Ms Leela, a woman with her hair tied back, wearing a green kurta",
}


def shot_prompt(ep: dict, line: dict) -> str:
    who = line.get("who") or "leela"
    text = (line.get("text") or "").strip()
    place = (ep.get("title_on_screen") or "the lesson").strip()
    person = CAST.get(who, CAST["leela"])
    return (
        "One continuous vertical 9:16 shot, five seconds, one camera. "
        f"{person}. They are in a real classroom with wooden desks and natural window light. "
        f"The lesson is {place}. They do exactly this and nothing else: {text} "
        "The object is in their hands and moves with the action. "
        "Real textures, soft daylight, no collage, no diagram, no labels, no extra arms, no second mouth."
    )


def shot_list(ep: dict, lines: list[dict]) -> list[dict]:
    return [
        {"who": line.get("who") or "leela", "text": line.get("text") or "", "prompt": shot_prompt(ep, line)}
        for line in lines
        if (line.get("text") or "").strip()
    ]
