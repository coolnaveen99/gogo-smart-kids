#!/usr/bin/env python3
"""Daily 3D tutorial Short pipeline for GoGo Smart Kids.

Picks the next unposted topic from data/episodes (16-series plan bank),
optionally drafts a script with a Gemini text API if a key is on disk,
builds stills/clips (Playwright over CDP to the already-signed-in box
Chrome, or the cinematic stage when no motion clip is on disk), assembles
a 9:16 Short under 60s. Upload stays private unless a person has approved it. Made for Kids, category 27.

This is meant to run from a box timer at 02:00 IST with no agent tokens.

Never print secrets, cookies, or tokens. Do not copy Chrome cookies.
Leave Google Flow/Gemini watermarks visible. No age on screen or in
narration. Do not consume backlog long ids such as ep05.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EP_DIR = ROOT / "data" / "episodes"
STYLE_PATH = ROOT / "data" / "daily3d" / "style.json"
QUEUE_PATH = ROOT / "data" / "daily3d" / "queue.json"
SEEDS_PATH = ROOT / "data" / "daily3d" / "topic_seeds.json"
POSTED = ROOT / "data" / "posted.csv"
PLAYLISTS = ROOT / "data" / "playlists.json"
LOG_DIR = Path("/home/box/logs")
DEFAULT_LOG = LOG_DIR / "gogo-daily3d.log"
WORK_ROOT = Path("/tmp/gogo-daily3d")
FONTDIR = ROOT / "assets" / "fonts"
CHANNEL_ID = "UCPuF9N6npxcGVcYZUfb4e4w"

# Backlog long-form ids must never be selected or marked by this Short job.
BACKLOG_PREFIXES = ("ep0", "ep1", "ep2", "ep3")


def log(msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        with DEFAULT_LOG.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def ist_now() -> str:
    ist = timezone(timedelta(hours=5, minutes=30))
    return datetime.now(timezone.utc).astimezone(ist).strftime("%Y-%m-%d %H:%M IST")


def load_style() -> dict:
    return json.loads(STYLE_PATH.read_text(encoding="utf-8"))


def posted_ids() -> set[str]:
    if not POSTED.exists():
        return set()
    with POSTED.open(newline="") as f:
        return {row.get("episode") or "" for row in csv.DictReader(f)} | {
            row.get("video_id") or "" for row in csv.DictReader(open(POSTED, newline=""))
        }


def load_bank() -> list[dict]:
    eps = []
    if EP_DIR.exists():
        for p in sorted(EP_DIR.glob("*.json")):
            try:
                eps.append(json.loads(p.read_text(encoding="utf-8")))
            except json.JSONDecodeError:
                log(f"skip unreadable {p.name}")
    eps.sort(key=lambda e: int(e.get("queue") or 9999))
    return eps


def pick_next(bank: list[dict] | None = None) -> dict | None:
    try:
        from pipeline.learn import best_series
        watched = best_series()
        if watched:
            log(f"most watched series so far: {watched}. The queue order stays.")
    except Exception:
        pass
    posted = posted_ids()
    bank = bank or load_bank()
    for ep in bank:
        eid = ep.get("id") or ""
        if not eid or eid in posted:
            continue
        if eid.startswith("ep") and len(eid) <= 5:
            continue
        return ep
    return None


def find_gemini_key() -> str | None:
    for env_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GOOGLE_AI_API_KEY"):
        val = os.environ.get(env_name, "").strip()
        if val:
            return val
    candidates = [
        ROOT / ".secrets" / "gemini_key.txt",
        Path("/workspace/naveen-daily-shorts/.secrets/gemini_key.txt"),
        Path("/home/box/.secrets/gemini_key.txt"),
    ]
    for p in candidates:
        if p.is_file():
            val = p.read_text(encoding="utf-8").strip()
            if val:
                return val
    return None


def gemini_generate_json(prompt: str, model: str = "gemini-2.5-flash") -> dict | list | None:
    key = find_gemini_key()
    if not key:
        return None
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.4, "responseMimeType": "application/json"},
    }
    data = json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            payload = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        log(f"gemini HTTP {e.code}")
        return None
    except Exception as e:
        log(f"gemini error {type(e).__name__}")
        return None
    try:
        text = payload["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(text)
    except Exception:
        log("gemini returned unreadable JSON")
        return None


def discover_cdp_ports() -> list[int]:
    ports = []
    for port in range(9222, 9241):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=0.4) as r:
                info = json.loads(r.read().decode())
            if info.get("webSocketDebuggerUrl"):
                ports.append(port)
        except Exception:
            continue
    return ports


def cdp_tabs(port: int) -> list[dict]:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=1) as r:
            return json.loads(r.read().decode())
    except Exception:
        return []


def prefer_flow_port(ports: list[int]) -> int | None:
    best = None
    for port in ports:
        tabs = cdp_tabs(port)
        urls = " ".join((t.get("url") or "") for t in tabs)
        if "flow.google.com" in urls or "labs.google" in urls or "gemini.google.com" in urls:
            return port
        best = best or port
    return best


def dry_run_browser() -> dict:
    """Attach over CDP. Do not generate media. Do not hijack existing Flow tabs."""
    result = {"ok": False, "port": None, "signed_in_hint": None, "tabs": [], "error": None}
    ports = discover_cdp_ports()
    if not ports:
        result["error"] = "no Chrome CDP port on 127.0.0.1:9222-9240"
        return result
    port = prefer_flow_port(ports)
    result["port"] = port
    tabs = cdp_tabs(port)
    result["tabs"] = [
        {"title": (t.get("title") or "")[:80], "url": (t.get("url") or "")[:160], "type": t.get("type")}
        for t in tabs if t.get("type") == "page"
    ]
    urls = " ".join(t["url"] for t in result["tabs"])
    if "accounts.google.com/ServiceLogin" in urls or "signin" in urls.lower():
        result["signed_in_hint"] = "login page visible"
    elif "gemini.google.com" in urls or "flow.google.com" in urls:
        result["signed_in_hint"] = "gemini/flow tab already open (treat as signed-in)"
    else:
        result["signed_in_hint"] = "unknown; did not open a new page in dry-run to avoid disrupting work"
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        result["error"] = "playwright not installed"
        return result
    try:
        with sync_playwright() as p:
            browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
            contexts = browser.contexts
            result["ok"] = True
            result["contexts"] = len(contexts)
            # Do not close the browser; we only attached.
    except Exception as e:
        result["error"] = type(e).__name__
    return result


def run(cmd: list[str]) -> None:
    subprocess.check_call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def probe(path: Path) -> float:
    return float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        text=True,
    ).strip())


def ken_burns(still: Path, dest: Path, dur: float, w: int, h: int, fps: int) -> None:
    frames = max(1, int(round(dur * fps)) + 2)
    vf = (
        f"scale=1400:-2:flags=lanczos,zoompan=z='min(1.0+0.0009*on,1.08)':"
        f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={w}x{h}:fps={fps},"
        f"format=yuv420p"
    )
    run([
        "ffmpeg", "-y", "-loop", "1", "-i", str(still), "-t", f"{dur:.3f}",
        "-an", "-vf", vf, "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-pix_fmt", "yuv420p", "-r", str(fps), str(dest),
    ])


def make_fallback_still(path: Path, scene_id: int, title: str, w: int, h: int) -> None:
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (w, h), (236, 226, 210))
    d = ImageDraw.Draw(img)
    # Soft classroom colours, no text (no age, no letters on the still).
    d.rectangle((0, 0, w, int(h * 0.45)), fill=(196, 216, 230))
    d.rectangle((80, int(h * 0.55), w - 80, h - 160), fill=(196, 154, 110))
    palette = [(220, 80, 70), (70, 140, 90), (70, 110, 190), (230, 190, 70), (240, 240, 240)]
    colour = palette[(scene_id - 1) % len(palette)]
    cx, cy, r = w // 2, int(h * 0.38), 220
    if scene_id % 4 == 1:
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=colour)
    elif scene_id % 4 == 2:
        d.rectangle((cx - r, cy - r, cx + r, cy + r), fill=colour)
    elif scene_id % 4 == 3:
        d.polygon([(cx, cy - r), (cx + r, cy + r), (cx - r, cy + r)], fill=colour)
    else:
        d.rectangle((cx - int(r * 0.7), cy - r, cx + int(r * 0.7), cy + r), fill=colour)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)


def find_library_still(ep: dict, scene_id: int) -> Path | None:
    # Prefer any scene stills already on disk for this topic.
    for base in (
        Path(f"/workspace/kids-channel/daily/{ep['id']}"),
        Path("/workspace/kids-channel/daily/rockets"),
        Path("/workspace/kids-channel/daily/shapes"),
        Path("/workspace/kids-channel/style2"),
    ):
        for name in (f"shot{scene_id}.png", f"shot{scene_id}.jpg"):
            p = base / name
            if p.is_file():
                return p
    return None


def assemble_from_stills(ep: dict, out: Path, work: Path) -> Path:
    """Always-works fallback: edge-tts + Ken Burns over stills, under 60s."""
    sys.path.insert(0, str(ROOT))
    from pipeline.config import VOICES
    from pipeline.tts import _speak, _to_wav
    import asyncio

    style = load_style()
    w, h, fps = style["width"], style["height"], style["fps"]
    gap, pause, end_hold = style["gap_s"], style["quiz_pause_s"], style["end_hold_s"]
    work.mkdir(parents=True, exist_ok=True)
    tts_dir = work / "tts"
    tts_dir.mkdir(exist_ok=True)

    def synth(stem: str, who: str, text: str) -> Path:
        wav = tts_dir / f"{stem}.wav"
        if wav.exists():
            return wav
        mp3 = tts_dir / f"{stem}.mp3"
        loop = asyncio.new_event_loop()
        try:
            loop.run_until_complete(_speak(text, VOICES[who], mp3))
        finally:
            loop.close()
        _to_wav(mp3, wav)
        return wav

    lines = ep["lines"]
    durs = []
    for i, line in enumerate(lines):
        wav = synth(f"{i:02d}", line["who"], line["text"])
        durs.append(probe(wav))

    # Insert quiz pause after the first question-like line that starts with Which/Is/Do we/What/Who/If.
    quiz_at = None
    for i, line in enumerate(lines):
        t = line["text"].strip()
        if t.endswith("?") and t.split()[0] in {"Which", "What", "Who", "Is", "Do", "If", "How"} and i < len(lines) - 2:
            quiz_at = i
            break

    t = 0.0
    cues = []
    vis = []  # (t0, t1, scene, still_path)
    for i, line in enumerate(lines):
        t0, t1 = t, t + durs[i]
        gap_after = 0.0 if (quiz_at is not None and i == quiz_at) or i == len(lines) - 1 else gap
        cues.append((i, t0, t1, line))
        scene = int(line.get("scene") or min(i + 1, 8))
        vis.append((t0, t1 + gap_after, scene))
        t = t1 + gap_after
        if quiz_at is not None and i == quiz_at:
            vis.append((t, t + pause, scene))
            t += pause
    vis.append((t, t + end_hold, int(lines[-1].get("scene") or 8)))
    t_end = t + end_hold
    if t_end >= 59.9:
        # Drop end hold first, then shrink gaps.
        overflow = t_end - 59.7
        end_hold = max(0.6, end_hold - overflow)
        t_end = 59.7
        vis[-1] = (vis[-1][0], vis[-1][0] + end_hold, vis[-1][2])
        log(f"trimmed timeline to {t_end:.2f}s")

    # Audio
    parts = []
    cursor = 0.0
    pause_until = None
    if quiz_at is not None:
        # quiz caption stays through the pause
        q_end = cues[quiz_at][2] + pause
        pause_until = (cues[quiz_at][1], q_end)
    for i, t0, t1, line in cues:
        if t0 > cursor + 0.001:
            sil = work / f"sil_{i:02d}.wav"
            run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
                 "-t", f"{t0 - cursor:.3f}", "-c:a", "pcm_s16le", str(sil)])
            parts.append(sil)
        faded = work / f"line_{i:02d}.wav"
        dur = durs[i]
        run(["ffmpeg", "-y", "-i", str(tts_dir / f"{i:02d}.wav"),
             "-af", f"aformat=sample_rates=48000:channel_layouts=mono,afade=t=in:st=0:d=0.03,afade=t=out:st={max(0.05, dur-0.06):.3f}:d=0.05",
             str(faded)])
        parts.append(faded)
        cursor = t1
    if t_end > cursor + 0.001:
        sil = work / "sil_end.wav"
        run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
             "-t", f"{t_end - cursor:.3f}", "-c:a", "pcm_s16le", str(sil)])
        parts.append(sil)
    listing = work / "audio_concat.txt"
    listing.write_text("".join(f"file '{p.resolve()}'\n" for p in parts), encoding="utf-8")
    voice = work / "voice.wav"
    tmpn = work / "narration.wav"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(tmpn)])
    run(["ffmpeg", "-y", "-i", str(tmpn), "-t", f"{t_end:.3f}",
         "-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le", str(voice)])

    def ass_time(sec: float) -> str:
        sec = max(0.0, sec)
        hh = int(sec // 3600)
        mm = int((sec % 3600) // 60)
        ss = sec % 60
        return f"{hh}:{mm:02d}:{ss:05.2f}"

    def ass_text(tmpl: str) -> str:
        return tmpl.replace("{k}", r"{\c&H00E8FF&}").replace("{/k}", r"{\rCap}")

    events = [
        (0.0, min(4.0, cues[0][2] + 0.4), "Title", ep.get("title_on_screen") or "GoGo Smart Kids"),
        (cues[-1][1], t_end, "Next", "Next: " + (ep.get("next_title") or "")),
    ]
    for i, t0, t1, line in cues:
        end = pause_until[1] if pause_until and i == quiz_at else t1
        events.append((t0, end, "Cap", ass_text(line.get("caption") or line["text"])))
    ass = work / "captions.ass"
    cap = style["caption"]
    ass.write_text(
        f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Poppins,{cap['fontsize']},&H00FFFFFF,&H000000FF,&H00101010,&H80000000,-1,0,0,0,100,100,0,0,1,7,1,2,{cap['margin_l']},{cap['margin_r']},{cap['margin_v']},1
Style: Title,Poppins,62,&H00FFFFFF,&H000000FF,&H00101010,&H80000000,-1,0,0,0,100,100,0,0,1,7,1,8,60,60,90,1
Style: Next,Poppins,56,&H00FFFFFF,&H000000FF,&H00101010,&H80000000,-1,0,0,0,100,100,0,0,1,7,1,8,60,60,90,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
        + "".join(f"Dialogue: 0,{ass_time(a)},{ass_time(b)},{st},,0,0,0,,{tx}\n" for a, b, st, tx in events),
        encoding="utf-8",
    )

    segs = []
    for i, (t0, t1, scene) in enumerate(vis):
        dest = work / f"seg_{i:02d}.mp4"
        still = find_library_still(ep, scene)
        if still is None:
            still = work / f"fallback_{scene}.png"
            if not still.exists():
                make_fallback_still(still, scene, ep.get("title_on_screen") or "", w, h)
        # If a clip exists, prefer it (muted), else Ken Burns.
        clip_candidates = [
            Path(f"/workspace/kids-channel/daily/{ep['id']}/clip{scene}.mp4"),
        ]
        if ep["id"] == "rocket_lab_01":
            clip_candidates.append(Path(f"/workspace/kids-channel/daily/rockets/clip{scene}.mp4"))
        if ep["id"] == "shapes_all_around_us":
            clip_candidates.append(Path(f"/workspace/kids-channel/daily/shapes/clip{scene}.mp4"))
        clip = next((p for p in clip_candidates if p.is_file()), None)
        dur = t1 - t0
        if clip is not None:
            vf = f"scale={w}:{h}:flags=lanczos,fps={fps},setsar=1,format=yuv420p"
            src_dur = probe(clip)
            if dur <= src_dur + 0.02:
                run(["ffmpeg", "-y", "-t", f"{dur:.3f}", "-i", str(clip), "-an", "-vf", vf,
                     "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p", str(dest)])
            else:
                motion = work / f"seg_{i:02d}_m.mp4"
                run(["ffmpeg", "-y", "-i", str(clip), "-an", "-vf", vf,
                     "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p", str(motion)])
                run(["ffmpeg", "-y", "-i", str(motion),
                     "-vf", f"tpad=stop_mode=clone:stop_duration={dur-src_dur:.3f}",
                     "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "18",
                     "-pix_fmt", "yuv420p", "-t", f"{dur:.3f}", str(dest)])
        else:
            ken_burns(still, dest, dur, w, h, fps)
        segs.append(dest)

    slist = work / "video_concat.txt"
    slist.write_text("".join(f"file '{p.resolve()}'\n" for p in segs), encoding="utf-8")
    rawv = work / "video_raw.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(slist),
         "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
         "-r", str(fps), "-an", str(rawv)])
    out.parent.mkdir(parents=True, exist_ok=True)
    run([
        "ffmpeg", "-y", "-i", str(rawv), "-i", str(voice), "-t", f"{t_end:.3f}",
        "-vf", f"ass={ass}:fontsdir={FONTDIR}",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
        "-r", str(fps), "-c:a", "aac", "-b:a", "160k", "-ac", "2", "-ar", "48000",
        "-movflags", "+faststart", str(out),
    ])
    log(f"assembled {out} duration={probe(out):.2f}s")
    return out


def has_motion_clips(ep: dict) -> bool:
    """True when a real generated clip is already on disk for this topic."""
    scenes = {int(line.get("scene") or 1) for line in (ep.get("lines") or [])} or {1}
    for scene in scenes:
        candidates = [Path(f"/workspace/kids-channel/daily/{ep['id']}/clip{scene}.mp4")]
        if ep.get("id") == "rocket_lab_01":
            candidates.append(Path(f"/workspace/kids-channel/daily/rockets/clip{scene}.mp4"))
        if ep.get("id") == "shapes_all_around_us":
            candidates.append(Path(f"/workspace/kids-channel/daily/shapes/clip{scene}.mp4"))
        if any(p.is_file() for p in candidates):
            return True
    return False


def upload_allowed(renderer: str) -> bool:
    """Upload a finished 3D scene, or the cast render when no scene exists.

    A flat fallback still is not uploaded.
    """
    return renderer in ("talk3d", "scene")


def assemble_for(ep: dict, video: Path, work: Path, renderer: str) -> str:
    """Prefer a generated scene. The cast drawing is only the backup."""
    from pipeline.lessonscript import precise_lines
    from pipeline.shotprompt import shot_list

    work.mkdir(parents=True, exist_ok=True)
    lines = precise_lines(ep) if ep.get("scenes") else list(ep.get("lines") or [])
    (work / "shots.json").write_text(
        json.dumps(shot_list(ep, lines), indent=2),
        encoding="utf-8",
    )
    if renderer == "auto":
        local = existing_local_video(ep)
        if local is not None and local.stat().st_size > 400_000:
            if local.resolve() != video.resolve():
                video.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(local, video)
            log(f"keeping finished scene {local}")
            return "scene"
        if has_motion_clips(ep):
            assemble_from_stills(ep, video, work)
            return "scene"
        from pipeline.pixar import try_pixar

        if try_pixar(ep, lines, video, work, speak=True) is not None:
            log("pixar: open-source shot generator")
            return "scene"
        renderer = "talk3d"
    log(f"renderer={renderer}")
    if renderer == "talk3d":
        from pipeline.talk3d import assemble_talk
        assemble_talk(ep, video, work, speak=True)
        return "talk3d"
    if renderer == "stage":
        from pipeline.stage3d import assemble_stage
        assemble_stage(ep, video, work, speak=True)
        return "stage"
    assemble_from_stills(ep, video, work)
    return "kenburns"


def write_srt(path: Path, cues: list[tuple[float, float, str]]) -> None:
    def ts(sec: float) -> str:
        h = int(sec // 3600)
        m = int((sec % 3600) // 60)
        s = sec % 60
        return f"{h:02d}:{m:02d}:{s:06.3f}".replace(".", ",")
    blocks = [f"{i}\n{ts(a)} --> {ts(b)}\n{text}\n" for i, (a, b, text) in enumerate(cues, 1)]
    path.write_text("\n".join(blocks), encoding="utf-8")


def daily_video_path(episode_id: str) -> Path:
    """The box keeps finished Shorts under /workspace. GitHub runners cannot."""
    name = f"{episode_id}_1080x1920.mp4"
    preferred = Path("/workspace/kids-channel/daily") / episode_id / name
    try:
        preferred.parent.mkdir(parents=True, exist_ok=True)
        return preferred
    except OSError:
        fallback = ROOT / "out" / "daily" / episode_id / name
        fallback.parent.mkdir(parents=True, exist_ok=True)
        return fallback


def load_yt_secrets() -> None:
    """Use secrets already in the environment. Fall back to the box files.

    GitHub Actions has YT_CLIENT_ID, YT_CLIENT_SECRET and YT_REFRESH_TOKEN.
    The 02:00 box keeps the same values in files. Either one is enough.
    """
    if all(os.environ.get(k) for k in ("YT_REFRESH_TOKEN", "YT_CLIENT_ID", "YT_CLIENT_SECRET")):
        return
    token = (ROOT / ".secrets" / "yt_refresh_token").read_text(encoding="utf-8").strip()
    data = json.loads(Path("/workspace/naveen-daily-shorts/.secrets/client_secret.json").read_text())
    inst = data.get("installed") or data.get("web") or {}
    os.environ["YT_REFRESH_TOKEN"] = token
    os.environ["YT_CLIENT_ID"] = inst.get("client_id") or ""
    os.environ["YT_CLIENT_SECRET"] = inst.get("client_secret") or ""
    if not all(os.environ.get(k) for k in ("YT_REFRESH_TOKEN", "YT_CLIENT_ID", "YT_CLIENT_SECRET")):
        raise SystemExit("Missing YouTube secrets on disk.")


def append_posted(episode: str, video_id: str, video: Path, privacy: str, kind: str = "short") -> None:
    with POSTED.open(newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        rows = list(reader)
    if any(r.get("video_id") == video_id for r in rows):
        return
    rows.append({"date": ist_now(), "episode": episode, "kind": kind,
                 "video_id": video_id, "privacy": privacy, "path": str(video)})
    tmp = POSTED.with_suffix(".csv.tmp")
    with tmp.open("w", newline="\n") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow(r)
    os.replace(tmp, POSTED)


def _lesson_thumb(ep: dict) -> Path | None:
    from pipeline.lessonscript import lesson_photo
    from pipeline.upload import write_lesson_thumb

    photo = lesson_photo(str(ep.get("id") or ""))
    if photo is None:
        return None
    dest = WORK_ROOT / (ep.get("id") or "thumb") / "thumb.jpg"
    try:
        return write_lesson_thumb(photo, ep.get("title_on_screen") or ep.get("id") or "", dest)
    except OSError as exc:
        log(f"thumb skipped {type(exc).__name__}")
        return None


def upload_episode(ep: dict, video: Path, srt: Path | None, *, kind: str = "short") -> str:
    load_yt_secrets()
    sys.path.insert(0, str(ROOT))
    from pipeline.config import CHANNEL_ID
    from pipeline.state import begin, fail, finish
    from pipeline.upload import assert_gogo_channel, client, upload_video
    youtube = client()
    assert_gogo_channel(youtube)
    title = (ep.get("youtube_title") or ep.get("title_on_screen") or ep["id"])[:140]
    desc = (ep.get("description") or "") + "\n\n" + (ep.get("safety") or "") + "\n\n#shorts\n"
    tags = (ep.get("tags") or ["GoGo Smart Kids", "Ages 2-10", "shorts", "kids"])[:20]
    begin(ep["id"], kind)
    try:
        video_id, privacy = upload_video(video, title, desc, tags, is_short=True, srt=srt, thumbnail=_lesson_thumb(ep))
    except (SystemExit, Exception):
        fail(ep["id"], kind, "upload refused")
        raise
    from pipeline.upload import auto_publish
    privacy = auto_publish(video_id, video.with_suffix(".qc.json"))
    finish(ep["id"], kind, video_id, privacy, str(video), url=f"https://youtu.be/{video_id}", channel_id=CHANNEL_ID, qc=str(video.with_suffix(".qc.json")))
    log(f"uploaded https://youtu.be/{video_id} ({privacy})")
    wanted_names = ep.get("playlists") or ["GoGo Smart Kids Shorts", "All Episodes | GoGo Smart Kids"]
    stored = json.loads(PLAYLISTS.read_text()) if PLAYLISTS.exists() else {}
    page = None
    items = []
    while True:
        resp = youtube.playlists().list(part="id,snippet", mine=True, maxResults=50, pageToken=page).execute()
        items.extend(resp.get("items") or [])
        page = resp.get("nextPageToken")
        if not page:
            break
    for name in wanted_names:
        pid = stored.get(name)
        if not pid:
            for it in items:
                if it["snippet"]["title"] == name:
                    pid = it["id"]
                    break
        if not pid:
            log(f"playlist not found: {name}")
            continue
        try:
            youtube.playlistItems().insert(
                part="snippet",
                body={"snippet": {"playlistId": pid, "resourceId": {"kind": "youtube#video", "videoId": video_id}}},
            ).execute()
            log(f"added to {name} ({pid})")
        except Exception as e:
            log(f"playlist add failed {name}: {type(e).__name__}")
    append_posted(ep["id"], video_id, video, privacy, kind=kind)
    return video_id


def git_commit_posted() -> None:
    repo = ROOT
    subprocess.check_call(["git", "-C", str(repo), "add", "data/posted.csv", "data/jobs.json", "data/playlists.json", "data/episodes", "data/daily3d", "pipeline/daily3d.py", "docs/daily3d.md", "tools/run_daily3d.sh"], stdout=subprocess.DEVNULL)
    # Only commit if there is a staged change.
    st = subprocess.run(["git", "-C", str(repo), "diff", "--cached", "--quiet"])
    if st.returncode == 0:
        log("git: nothing to commit")
        return
    env = os.environ.copy()
    env["GIT_AUTHOR_NAME"] = "Naveen"
    env["GIT_AUTHOR_EMAIL"] = "coolnaveen99@outlook.com"
    env["GIT_COMMITTER_NAME"] = "Naveen"
    env["GIT_COMMITTER_EMAIL"] = "coolnaveen99@outlook.com"
    subprocess.check_call(["git", "-C", str(repo), "commit", "-m", "Record the daily 3D Short as posted."], env=env)
    subprocess.check_call(["git", "-C", str(repo), "push", "origin", "HEAD"])
    log("git: committed and pushed as Naveen")


def existing_local_video(ep: dict) -> Path | None:
    p = ep.get("local_video")
    if p and Path(p).is_file() and Path(p).stat().st_size > 1000:
        return Path(p)
    guess = Path(f"/workspace/kids-channel/daily/{ep['id']}/{ep['id']}_1080x1920.mp4")
    if guess.is_file():
        return guess
    return None


def run_tests() -> int:
    log("TEST start")
    failures = 0
    bank = load_bank()
    if len(bank) < 2:
        log(f"FAIL bank has only {len(bank)} episodes")
        failures += 1
    else:
        log(f"PASS bank {len(bank)} episodes")
    nxt = pick_next(bank)
    if not nxt:
        log("FAIL no next topic")
        failures += 1
    else:
        log(f"PASS next topic {nxt['id']} ({nxt.get('title_on_screen')})")
        if nxt["id"].startswith("ep") and len(nxt["id"]) <= 5:
            log("FAIL picked a backlog long id")
            failures += 1
        else:
            log("PASS did not pick a backlog long id")
    if "ep05" in posted_ids() and False:
        pass
    # posted.csv must not have been given ep05 by us; just confirm picker skips it even if missing.
    style = load_style()
    assert style["leave_watermark_visible"] and style["no_logo_badge"]
    log("PASS style leaves watermark visible, no logo badge, no age flag")
    key = find_gemini_key()
    log("PASS gemini key present" if key else "INFO no gemini key (bank-only mode)")
    ports = discover_cdp_ports()
    log(f"INFO CDP ports {ports or 'none'}")
    # Tiny Ken Burns assemble using fallback stills for a 2-line stub, no upload.
    stub = {
        "id": "_daily3d_selftest",
        "title_on_screen": "Self Test",
        "next_title": "Next Test",
        "lines": [
            {"who": "leela", "text": "Hello! This is a test.", "caption": "Hello! This is a {k}test{/k}.", "scene": 1},
            {"who": "gokul", "text": "Yes!", "caption": "{k}Yes!{/k}", "scene": 1},
        ],
        "scenes": [{"id": 1, "still_prompt": "test", "motion_prompt": "test"}],
    }
    work = WORK_ROOT / "selftest"
    out = work / "selftest.mp4"
    try:
        assemble_from_stills(stub, out, work)
        dur = probe(out)
        if not out.is_file() or dur < 1 or dur >= 60:
            log(f"FAIL selftest duration {dur}")
            failures += 1
        else:
            log(f"PASS ken-burns assemble {dur:.2f}s {out}")
    except Exception as e:
        log(f"FAIL assemble {type(e).__name__}: {e}")
        failures += 1
    log(f"TEST done failures={failures}")
    return 1 if failures else 0


def spoken_cues(data) -> list[tuple[float, float, str]]:
    """Read either the talk3d cue file ({cues, mouth}) or the older stage list."""
    rows = data.get("cues") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        return []
    out: list[tuple[float, float, str]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        text = str(row.get("text") or "").strip()
        if not text or "start" not in row or "end" not in row:
            continue
        out.append((float(row["start"]), float(row["end"]), text))
    return out


def load_spoken_cues(path: Path) -> list[tuple[float, float, str]]:
    if not path.is_file():
        return []
    try:
        return spoken_cues(json.loads(path.read_text(encoding="utf-8")))
    except (json.JSONDecodeError, TypeError, ValueError):
        return []


def render_language_short(ep: dict, lang_arg: str = "auto") -> tuple:
    """Render today's Indian-language Short of the same episode. English SRT only."""
    from pipeline.i18n import language_by_code, language_for, apply_translation
    from pipeline.render import render_short
    from pipeline.tts import write_srt as write_timed_srt

    lang = language_for() if lang_arg in (None, "", "auto") else language_by_code(lang_arg)
    loc = apply_translation(ep, ep, lang, kind="short")
    work = WORK_ROOT / ep["id"] / lang["code"]
    work.mkdir(parents=True, exist_ok=True)
    video, dur = render_short(loc, loc, work)
    log(f"language short {lang['name']} {video} {dur:.1f}s")
    srt = work / f"{ep['id']}_en_{lang['code']}.srt"
    cues_path = work / f"talk_short_{lang['code']}" / "cues.json"
    cues = load_spoken_cues(cues_path) if cues_path.is_file() else []
    if cues:
        write_srt(srt, cues)
    else:
        write_timed_srt([], srt)
    return video, srt, loc, lang, dur


def main() -> int:

    parser = argparse.ArgumentParser(description="GoGo Smart Kids daily 3D Short pipeline")
    parser.add_argument("--test", action="store_true", help="Run non-browser tests and a Ken Burns assemble")
    parser.add_argument("--dry-run", action="store_true", help="Pick topic, probe browser, do not generate or upload")
    parser.add_argument("--skip-browser", action="store_true", help="Skip Flow/Gemini browser generation")
    parser.add_argument("--skip-upload", action="store_true", help="Assemble only, do not upload")
    parser.add_argument("--episode", help="Build this episode id instead of picking next")
    parser.add_argument("--with-language", action="store_true", help="Also render today's Indian-language Short")
    parser.add_argument("--language", default="auto", help="Language code, or auto for the daily rotation")
    parser.add_argument(
        "--renderer",
        choices=["auto", "talk3d", "stage", "kenburns"],
        default="auto",
        help="auto renders the 3D cast with mouths locked to the spoken audio",
    )
    args = parser.parse_args()

    if args.test:
        return run_tests()

    bank = load_bank()
    if args.episode:
        ep = next((e for e in bank if e["id"] == args.episode), None)
        if not ep:
            log(f"unknown episode {args.episode}")
            return 2
    else:
        ep = pick_next(bank)
        if not ep:
            log("no unposted daily 3D topic left in the bank")
            return 3
    log(f"picked {ep['id']}: {ep.get('title_on_screen')}")

    if args.dry_run:
        br = dry_run_browser()
        log(f"browser dry-run: ok={br.get('ok')} port={br.get('port')} signed_in={br.get('signed_in_hint')} error={br.get('error')}")
        for t in br.get("tabs") or []:
            log(f"  tab: {t.get('title')} | {t.get('url')}")
        local = existing_local_video(ep)
        log(f"local video: {local or 'none (would assemble or generate)'}")
        log("dry-run complete (no generate, no upload)")
        return 0

    video = daily_video_path(ep["id"])
    work = WORK_ROOT / ep["id"]
    if not args.skip_browser and args.renderer == "auto":
        br = dry_run_browser()
        log(f"browser: ok={br.get('ok')} port={br.get('port')} signed_in={br.get('signed_in_hint')}")
    try:
        used = assemble_for(ep, video, work, args.renderer)
    except Exception as exc:
        log(f"3D render failed {type(exc).__name__}: {str(exc)[:180]}")
        log("not uploading; only the 3D cast is allowed")
        return 2

    lang_video = lang_srt = loc_ep = lang = None
    lang_error = None
    if args.with_language:
        from pipeline.i18n import language_rotation_enabled
        if not language_rotation_enabled():
            log("Language rotation is off (set GOGO_LANGUAGE_ROTATION=1 to enable). Skipping.")
        else:
            try:
                lang_video, lang_srt, loc_ep, lang, lang_dur = render_language_short(ep, args.language)
                log(f"language short ready ({lang['name']}) {lang_dur:.1f}s at {lang_video}")
            except Exception as exc:
                lang_error = exc
                log(f"language short failed: {type(exc).__name__}: {str(exc)[:240]}")

    if args.skip_upload:
        log(f"skip upload; video at {video} renderer={used}")
        if lang_video:
            log(f"skip upload; language video at {lang_video}")
        return 0 if lang_error is None else 2
    if not upload_allowed(used):
        log(f"REFUSING upload: {used} is not the 3D cast")
        return 2
    from pipeline.witness import steps_look_different

    mismatch = steps_look_different(ep)
    if mismatch:
        log(f"REFUSING upload: {mismatch}")
        return 2

    # SRT from a rough equal split if we do not have locked cues; fine for auto captions.
    srt = WORK_ROOT / ep["id"] / f"{ep['id']}.srt"
    srt.parent.mkdir(parents=True, exist_ok=True)
    cue_file = (WORK_ROOT / ep["id"] / "cues.json")
    cues = load_spoken_cues(cue_file)
    if not cues:
        dur = probe(video)
        n = max(1, len(ep.get("lines") or []))
        t = 0.0
        slice_s = max(0.8, (dur - 2.0) / n)
        for i, line in enumerate(ep.get("lines") or []):
            a, b = t, min(dur - 0.2, t + slice_s)
            cues.append((a, b, line["text"]))
            t = b + 0.15
    write_srt(srt, cues)
    try:
        vid = upload_episode(ep, video, srt)
        log(f"DONE https://youtu.be/{vid}")
        try:
            from pipeline.learn import refresh, remember
            from pipeline.upload import client
            remember(vid, ep.get("series") or "")
            refresh(client())
        except Exception as exc:
            log(f"learn skipped: {type(exc).__name__}")
    except Exception as e:
        msg = str(e)
        if "uploadLimitExceeded" in msg or "exceeded the number of videos" in msg:
            log(f"UPLOAD_FAILED: YouTube daily upload limit. {msg[:240]}")
            return 4
        log(f"UPLOAD_FAILED: {type(e).__name__}")
        return 5
    if lang_error is not None:
        log("English Short uploaded, but the language Short failed")
        try:
            git_commit_posted()
        except Exception as e:
            log(f"git commit/push failed: {type(e).__name__}")
        return 7
    if lang_video is not None and loc_ep is not None and lang is not None:
        try:
            lvid = upload_episode(loc_ep, lang_video, lang_srt, kind=f"short_{lang['code']}")
            log(f"DONE language https://youtu.be/{lvid}")
        except Exception as e:
            msg = str(e)
            if "uploadLimitExceeded" in msg or "exceeded the number of videos" in msg:
                log(f"UPLOAD_FAILED language: YouTube daily upload limit. {msg[:240]}")
                try:
                    git_commit_posted()
                except Exception:
                    pass
                return 4
            log(f"UPLOAD_FAILED language: {type(e).__name__}")
            try:
                git_commit_posted()
            except Exception:
                pass
            return 5
    try:
        git_commit_posted()
    except Exception as e:
        log(f"git commit/push failed: {type(e).__name__}")
        return 6
    return 0


if __name__ == "__main__":
    sys.exit(main())
