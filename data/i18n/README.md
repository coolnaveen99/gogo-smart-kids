# Indian-language scripts

One folder per language code (`ta`, `hi`, `te`, `kn`, `ml`, `bn`, `mr`, `gu`, `ur`).
Each episode needs a JSON file with the same id as `data/episodes/` or `data/scripts/`.

Required fields: `title`, `youtube_title`, `short_title`, `description`, and
`lines` (plus `short_lines` for long episodes that have a Short cut).

Line count and speaker order must match the English script one-for-one.
The pipeline speaks the translated `text`, and uses the original English
line as the on-screen caption and the uploaded SRT. Do not add a translated
subtitle file.

Voices are the free edge-tts `*-IN-*Neural` voices in `pipeline/i18n.py`.
There is no paid translation API. Add new episodes here before they go out.
