"""Refuse a lesson whose picture does not change with the words.

A normal uploader only checks that a file exists. This checks that the
first step and the last step are different pictures, so a video cannot
say "pour the yellow" while the frame stays on the blue.
"""
from __future__ import annotations

import numpy as np

from pipeline.lessonscript import objects_of, precise_lines


def steps_look_different(ep: dict) -> str | None:
    objects = objects_of(ep)
    if not objects:
        return None
    lines = precise_lines(ep) if ep.get("scenes") else list(ep.get("lines") or [])
    acts = []
    for line in lines:
        try:
            act = int(line.get("act") or 0)
        except (TypeError, ValueError):
            act = 0
        if act > 0:
            acts.append((act, line.get("who") or "leela"))
    if len(set(a for a, _ in acts)) < 2:
        return None
    from pipeline.talk3d import render_frame

    first, last = acts[0], acts[-1]
    early = render_frame(
        0.4, first[1], "rest", [], "", False,
        act=first[0], act_t=0.85, episode_id=str(ep.get("id") or ""), objects=objects,
    )
    late = render_frame(
        0.4, last[1], "rest", [], "", False,
        act=last[0], act_t=0.95, episode_id=str(ep.get("id") or ""), objects=objects,
    )
    diff = float(np.abs(early.astype(np.int16) - late.astype(np.int16)).mean())
    if diff < 2.0:
        return "the picture does not change between the first step and the last step"
    return None
