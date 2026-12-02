# Daily 3D tutorial Short pipeline

A box timer at **02:00 IST** runs `tools/run_daily3d.sh`, which calls
`python -m pipeline.daily3d`. No agent tokens are required.

## What it does

1. Picks the next topic from `data/episodes/*.json` (the 16-series plan)
   that is not already in `data/posted.csv`. It never consumes backlog
   long-form ids such as `ep05`.
2. Uses the pre-written script and 8 scene prompts in that JSON. If a
   Gemini / Google AI key exists on disk or in `GEMINI_API_KEY` /
   `GOOGLE_API_KEY` (never printed), a future topic can be drafted via
   the text API. Otherwise the bank is the source of truth.
3. Stills and clips: attach Playwright over CDP to the box's already
   signed-in Chrome (ports `127.0.0.1:9222-9240`). It does **not** copy
   cookies or tokens. Google Flow (Omni 1.2 Flash, 9:16, image-to-video)
   and gemini.google.com UIs are fragile; if generation fails or quota
   is hit, the job **always** falls back to a Ken Burns pan/zoom over
   available stills, or simple generated stills, so a video still posts.
4. ffmpeg assembly matches the handmade Shorts: 1080×1920, under 60s,
   edge-tts en-IN **+8%**, 1–2s pauses, Poppins captions (white, dark
   outline, key words yellow) in the lower-third left/centre, clear of
   the lower-right Google watermark (left visible, no logo badge). Clip
   audio is muted. No age on screen or in narration.
5. Upload is public, Made for Kids, category 27, English captions, and
   the series playlists. Then `data/posted.csv` is updated and committed
   as **Naveen &lt;coolnaveen99@outlook.com&gt;**.

## Commands

```
# Non-browser tests + a short Ken Burns assemble (no upload)
.venv/bin/python -m pipeline.daily3d --test

# Pick next topic and probe the signed-in Chrome (no generate, no upload)
.venv/bin/python -m pipeline.daily3d --dry-run

# Assemble the next (or named) topic, skip browser, skip upload
.venv/bin/python -m pipeline.daily3d --skip-browser --skip-upload
.venv/bin/python -m pipeline.daily3d --episode count_more_less --skip-browser --skip-upload
```

Log file: `/home/box/logs/gogo-daily3d.log`.

## Schedule

The box `/etc/localtime` is UTC. This image has **no cron package** and
**no systemd as PID 1**, so a small watchdog loop is used instead of
crontab (the crontab line below is the equivalent if cron is added later).

The watchdog `tools/daily3d_watchdog.sh` is running and will fire at
**02:00 IST**. If the box is replaced, start it again with:

```
nohup /workspace/repos/gogo-smart-kids/tools/daily3d_watchdog.sh >/dev/null 2>&1 &
```

```
# IST 02:00  ==  20:30 UTC
# crontab equivalent, if cron is added later:
CRON_TZ=Asia/Kolkata
0 2 * * * /workspace/repos/gogo-smart-kids/tools/run_daily3d.sh

# or, on a UTC crontab:
30 20 * * * /workspace/repos/gogo-smart-kids/tools/run_daily3d.sh
```

Install the timer:

```
/workspace/repos/gogo-smart-kids/tools/install_daily3d_timer.sh
```

## What is solid vs fragile

**Works reliably:** topic picker, script bank, TTS, Ken Burns / clip
assembly, captions, watermark-safe layout, upload helpers, posted.csv,
commit authoring, existing local videos (so a finished encode can upload
on the next run if YouTube's daily upload cap has cleared).

**Fragile:** driving gemini.google.com and labs.google / Flow in a live
Chrome tab. Selectors change, quotas hit, and other work may already be
using the signed-in profile. The job will not hijack an in-progress Flow
tab during a dry run, and it must fall back to stills rather than fail.

Do not cover or remove Google's visible Flow/Gemini watermark.
