# GoGo Smart Kids

Automated study-help cartoons for the YouTube channel
[GoGo Smart Kids](https://www.youtube.com/@gogosmartkids)
(`UCPuF9N6npxcGVcYZUfb4e4w`).

Gobika (elder sister), Gokul Raam (younger brother) and their teacher
Ms. Leela teach ages 2 to 10 (pre-school to Class 5), in English (en-IN voices).
Little-band days (ages 2–5) cover colours, numbers, ABC, shapes and good habits.
Big-band days (ages 6–10) cover simple science, easy maths, geography, history
and the solar system. The two bands alternate day by day.

This is a **public** repo so GitHub Actions standard Linux minutes stay
free. It is a sibling of the private Naveen Daily pipeline, not a copy
of that channel. Do not upload kids videos to Naveen Daily.

## What it makes

- One 16:9 long video a day (**5–8 min** little band, **8–12 min** big band) plus one **45–60 second** Short.
- Locked character art, unique classroom props per lesson (to stay on
  the right side of YouTube’s inauthentic-content rules).
- `selfDeclaredMadeForKids: true`. Uploads stay **private** until you
  review them in YouTube Studio.
- English captions (`.srt`) generated from the narration. Tamil and
  Hindi caption files can be added later under `data/captions/` — full
  lesson translations are not auto-invented here.

The first seven episode scripts are pre-written in `data/scripts/`.
The thirty-episode backlog is in `data/episodes.json`.

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# also needs ffmpeg on your PATH

python -m pipeline.run --episode ep01 --skip-upload
# files land in out/ep01_long.mp4, out/ep01_short.mp4, out/ep01_en.srt
```

## YouTube authorization (required before any upload)

The Naveen Daily refresh token will **not** work here. You must complete
a fresh OAuth consent and **pick the GoGo Smart Kids channel**.

The bot does not sign in for you. Follow **[docs/youtube-oauth.md](docs/youtube-oauth.md)**.

Short version: on a computer that can open `http://localhost:8765/`,

```bash
python tools/get_refresh_token.py /path/to/client_secret.json
```

Open the printed URL, sign in as `tnavkum@gmail.com`, pick
**GoGo Smart Kids** (not Naveen Daily), approve the scopes, then store
secrets with `gh secret set` from the files under `.secrets/` — never
paste tokens into chat or into this repo.

You may reuse the existing Desktop OAuth client from the
naveen-daily-shorts Google Cloud project.

## GitHub Actions

`.github/workflows/daily.yml` runs at 5:00 PM IST and uploads the next
unposted scripted episode (starting at ep02). Videos stay **private**.
You can still tick skip upload on a manual dispatch to render only.

## Voices

| Character | edge-tts voice |
|-----------|----------------|
| Ms. Leela | `en-IN-NeerjaNeural` |
| Gobika | `en-IN-NeerjaExpressiveNeural` |
| Gokul Raam | `en-IN-PrabhatNeural` |

## License notes

Poppins fonts are under the SIL Open Font License (see `assets/fonts/OFL.txt`).
Character and logo art in `assets/` is for this channel. Do not put
OAuth tokens or client secrets in git.
