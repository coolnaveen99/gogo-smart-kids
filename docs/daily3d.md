# Daily 3D tutorial Short pipeline

The daily Short is run at **02:00 IST** by `.github/workflows/daily3d.yml`
(`cron: "30 20 * * *"`, 20:30 UTC). The box watchdog is stopped so it
does not double-run with GitHub. `python -m pipeline.daily3d`. No agent
tokens are required.

## What it does

1. Picks the next topic from `data/episodes/*.json` (the ages 9-15 bank, `band: teen`)
   that is not already in `data/posted.csv`. It never consumes backlog
   long-form ids such as `ep05`.
2. Builds a precise spoken script from that topic: the objects in the scene
   (paint and a mixing plate, a tap and soap, a balloon on a string), then the
   idea, a yes-or-no check, and the safety line. A photo of those objects
   plays above the cast. The photo files live in `assets/lessons/`.
3. Every Short uses the **3D lip-sync** cast: Gobika, Gokul Raam and Ms. Leela
   stand in the classroom. Rhubarb picks the mouth shape from the waveform.
   The mouth eases open with the loudness of the voice, and only the lips
   move, so the eyes do not pop. The spoken word turns yellow.
   If the 3D render fails, the cinematic stage is used, then Ken Burns stills.
   Browser generation stays best-effort and is not required.
4. ffmpeg assembly matches the handmade Shorts: 1080×1920, under 60s,
   edge-tts en-IN **+8%**, 1–2s pauses, Poppins captions (white, dark
   outline, key words yellow) in the lower-third left/centre, clear of
   the lower-right Google watermark (left visible, no logo badge). Clip
   audio is muted. No age on screen or in narration.
5. Upload starts private, then goes public automatically when the saved quality report passes (`GOGO_AUTO_PUBLISH=0` turns this off). Made for Kids, category 27, English captions, and
   the series playlists. Then `data/posted.csv` is updated and committed
   as **Naveen &lt;coolnaveen99@outlook.com&gt;**.

## Commands

```
# Non-browser tests + a short Ken Burns assemble (no upload)
.venv/bin/python -m pipeline.daily3d --test

# Pick next topic and probe the signed-in Chrome (no generate, no upload)
.venv/bin/python -m pipeline.daily3d --dry-run

# Assemble a local preview that is not the 3D cast. These are not uploaded.
.venv/bin/python -m pipeline.daily3d --renderer stage --skip-browser --skip-upload --episode t_sun_scale
.venv/bin/python -m pipeline.daily3d --renderer kenburns --skip-browser --skip-upload

# One-frame self test of the stage (silence, no YouTube)
.venv/bin/python -m pipeline.stage3d --selftest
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

**Works reliably:** topic picker, script bank, word-timed script reading,
cinematic stage (no browser), Ken Burns / clip assembly, captions,
watermark-safe layout, resumable upload with a same-title guard,
posted.csv, commit authoring, existing local videos.

**Fragile:** driving gemini.google.com and labs.google / Flow in a live
Chrome tab. Selectors change, quotas hit, and other work may already be
using the signed-in profile. The job will not hijack an in-progress Flow
tab during a dry run, and it must fall back to stills rather than fail.

Do not cover or remove Google's visible Flow/Gemini watermark.
