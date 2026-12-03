"""One filmed classroom shot per spoken line.

The picture should feel like a parent filmed the lesson, not like a generated
cartoon. The same three people, the same clothes, and the same table stay
in every shot. The object is really in their hands.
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
        "Photographed vertical 9:16 classroom, five seconds, one continuous camera. "
        "Natural window light, real skin, real cloth, real paint, shallow depth of field, "
        "a close-up on the speaker as if a parent is filming the table. "
        f"{person}. The other two stay at the same table, smaller in frame, not copies. "
        f"The lesson is {place}. The speaker does exactly this and only this: {text} "
        "The object is a real prop in their hands, with the same light as their face. "
        "The mouth is part of the face and moves only with the words. "
        "No cartoon, no plastic skin, no cutout, no collage, no diagram, no labels, "
        "no extra arms, no second mouth, no morphing."
    )