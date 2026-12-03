"""One filmed classroom shot per spoken line.

The generator only draws what this prompt names. The room, the light, the
table and every object are written out, so a shot is not an empty close-up.
"""
from __future__ import annotations

from pipeline.lessonscript import objects_of

CAST = {
    "gobika": (
        "Gobika, a young Indian girl, about seven, two black pigtails with yellow bows, "
        "white cotton shirt, blue skirt, white socks, standing at the near side of the table"
    ),
    "gokul": (
        "Gokul, a young Indian boy, about seven, short black hair, round glasses, "
        "white cotton shirt, blue shorts, white socks, standing at the near side of the table"
    ),
    "leela": (
        "Ms Leela, an Indian teacher, hair tied back in a low knot, green cotton kurta, "
        "small gold earrings, standing just behind the children"
    ),
}

ROOM = (
    "Environment: a real Indian primary classroom in the morning. "
    "Pale cream walls, a green chalkboard far behind and out of focus, a low wooden table "
    "with visible grain filling the lower half of the frame, light floor tiles, "
    "a window on the left with thin white curtains. "
    "Background: no posters with words, no clocks unless the lesson names one, "
    "no extra children, a soft blur so only the table and the speaker are sharp. "
    "Natural window light from the left, warm and soft, one gentle shadow of the hands on the wood."
)


def _objects(ep: dict) -> str:
    items = [item.strip() for item in objects_of(ep) if item.strip()]
    if not items:
        return (
            "Objects: only the real prop the spoken line names. "
            "It sits on the wooden table, full size, with a soft shadow, and then moves into their hands."
        )
    named = ", ".join(items)
    return (
        f"Objects on the wooden table, in this order, and no others: {named}. "
        "Each one is a real prop, child sized, with weight, a soft shadow on the wood, "
        "and no printed label. Nothing floats."
    )


def shot_prompt(ep: dict, line: dict) -> str:
    who = line.get("who") or "leela"
    text = (line.get("text") or "").strip()
    place = (ep.get("title_on_screen") or "the lesson").strip()
    person = CAST.get(who, CAST["leela"])
    return (
        "Photographed vertical 9:16, five seconds, one continuous camera at a child's eye height. "
        f"{ROOM} "
        f"{_objects(ep)} "
        "Natural window light, real skin with pores, real cloth weave, real paint, shallow depth of field, "
        "a close-up on the speaker as if a parent is filming the table. "
        f"{person}. The other two stay at the same table, smaller in frame, same clothes as always, not copies. "
        f"The lesson is {place}. The speaker does exactly this and only this: {text} "
        "Show the hands doing that step: fingers close around the real prop, the prop moves, "
        "and the result of the step is visible before the shot ends. "
        "The object is a real prop in their hands, with the same light as their face. "
        "The mouth is part of the face and moves only with the words. "
        "No cartoon, no plastic skin, no cutout, no collage, no diagram, no labels, "
        "no extra arms, no extra fingers, no second mouth, no morphing, no text on screen."
    )


def shot_list(ep: dict, lines: list[dict]) -> list[dict]:
    return [
        {"who": line.get("who") or "leela", "text": line.get("text") or "", "prompt": shot_prompt(ep, line)}
        for line in lines
        if (line.get("text") or "").strip()
    ]
