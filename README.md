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

- One 16:9 long video a day (**5–8 min** little band, **8–12 min** big band) plus one Short under 60 seconds.
- Locked character art, unique classroom props per lesson (to stay on
  the right side of YouTube’s inauthentic-content rules).
- `selfDeclaredMadeForKids: true`. A new upload stays **private** unless someone has watched it and set `YOUTUBE_PUBLISH_APPROVED=1` together with `YOUTUBE_PRIVACY_STATUS=public`. A review upload stays unlisted.
- The first spoken line names the lesson. Titles do not carry `#shorts` (the description still does). A lesson photo is sent as the thumbnail.
- English captions (`.srt`) generated from the narration. Tamil and
  Hindi caption files can be added later under `data/captions/` — full
  lesson translations are not auto-invented here.

The first long ages 9-15 script is `data/scripts/t_long_orbits.json`.
The long-form backlog is in `data/episodes.json`. Kindergarten scripts
and Shorts live in `data/scripts_retired/` and `data/episodes_retired/`.

## Ages 9-15 (from 3 Dec 2026)

The channel now teaches Class 4 to 10. Kindergarten topics (ABC, colours,
counting, basic shapes) are retired, so neither the 2 AM Short nor the
5 PM long video can pick them. New episodes use `"band": "teen"` and a
`"theme"` (`space`, `lab`, `board`, `tech`, `body`, `nature`, `quiz`, `code`).

Every episode, including ages 9-15 (`band: teen`), is rendered with the
classroom close-up talk3d renderer (the same look as the matched rocket
lesson). Topic wording and the teen script rules stay. Voice rates stay
at the natural Indian-English settings (about -6% to -8%).

A long script is checked with the long rules (no 22-word or repeat limit).
**Auto-publish:** after upload, a video goes public only if its saved quality
report (`*.qc.json`) passed; otherwise it stays private. Set
`GOGO_AUTO_PUBLISH=0` to keep everything private.

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# also needs ffmpeg on your PATH

python -m pipeline.run --episode t_long_orbits --skip-upload
# files land in out/t_long_orbits_long.mp4, out/t_long_orbits_short.mp4, out/t_long_orbits_en.srt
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

## Cinematic stage and script reading

The 02:00 IST Short (`python -m pipeline.daily3d`) and the 5:00 PM Actions
job both render `pipeline/talk3d.py`: the 3D cast, a photo of that lesson's
objects, and a script that names those objects in order. The mouth eases
open with the voice, and only the lips move. Speech is at a normal pace, with a
short pause after a question. Captions sit on a dark plate in large type.
Picture is 24 frames a second, and the voice is levelled for a phone speaker.
Upload uses resumable retries and will not send the
same title twice inside 36 hours. If the 3D render fails, nothing is uploaded.
A flat cutout or a Ken Burns still can be previewed with `--skip-upload` only.

This is original channel art. It is not a film-studio character pack, and
this repo stays public so GitHub Actions minutes stay free.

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

## Daily Indian-language version

Each day the channel also publishes one Short and one long video in a rotating
Indian language, voiced with free `edge-tts` Indian Neural voices. The
languages cycle Tamil, Hindi, Telugu, Kannada, Malayalam, Bengali, Marathi,
Gujarati and Urdu, starting 6 December 2026 with Tamil.

The spoken script, title and description are translated (files under
`data/i18n/`). On-screen captions and the YouTube subtitle track stay English.
No translated subtitle track is uploaded.

To stay inside YouTube's four-upload daily quota, the 2:00 AM IST job posts
the English Short plus that day's language Short, and the 5:00 PM IST job
posts the English long plus that day's language long. The afternoon job no
longer uploads an English Short of the long episode (the morning job already
posts the day's English Short).
