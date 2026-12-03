"""One Pixar-style shot per spoken line.

The polished 3D Shorts are one rendered scene, not a photo with a chart on top.
The speaker fills the frame, the mouth belongs to the face, and the object
is in their hands under the same light as the room.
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
        "Pixar-style 3D animated vertical 9:16 shot, five seconds. "
        "Feature-film render: soft skin, big expressive eyes, rounded forms, "
        "global illumination, shallow depth of field, a close-up on the speaker. "
        f"{person}. The other two children stay in the classroom behind them, smaller in frame. "
        f"The lesson is {place}. The speaker does exactly this: {text} "
        "The object is a real 3D prop in their hands, lit by the same window light as their face. "
        "The mouth is part of the face and moves with the words. "
        "No cutout, no collage, no diagram, no labels, no extra arms, no second mouth."
    )


def shot_list(ep: dict, lines: list[dict]) -> list[dict]:
    return [
        {"who": line.get("who") or "leela", "text": line.get("text") or "", "prompt": shot_prompt(ep, line)}
        for line in lines
        if (line.get("text") or "").strip()
    ]
