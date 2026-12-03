# YouTube OAuth for GoGo Smart Kids

Uploads on this repo must go to **GoGo Smart Kids**
(`UCPuF9N6npxcGVcYZUfb4e4w`, [@gogosmartkids](https://www.youtube.com/@gogosmartkids)),
a Brand Channel on `tnavkum@gmail.com`. They must **not** go to Naveen Daily.

The refresh token already stored on `coolnaveen99/naveen-daily-shorts` is for
Naveen Daily. It cannot be reused here.

## What you can reuse

The same Google Cloud project and **Desktop** OAuth client
(`YT_CLIENT_ID` / `YT_CLIENT_SECRET`) from the naveen-daily-shorts project
are fine. You only need a **new consent** that mints a new refresh token
tied to the GoGo channel.

The OAuth app is still in **Testing** mode unless you have published it.
Testing refresh tokens expire after about 7 days. Publishing the consent
screen to Production (the unverified-app warning is expected) stops that
weekly expiry.

## Browser steps (you do these; the bot does not sign in)

On a computer where a browser can open `http://localhost:8765/` (your own
computer is best):

1. Download the Desktop OAuth client JSON from Google Cloud Console
   (APIs & Services → Credentials → the existing Desktop client), or reuse
   the `client_secret.json` you already have for Naveen Daily. Keep that
   file off git.
2. In a checkout of this repo:

   ```bash
   python -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   python tools/get_refresh_token.py /path/to/client_secret.json
   ```

3. The script prints an **authorization URL** and waits. Open that URL in
   your browser.
4. Sign in as **tnavkum@gmail.com**.
5. Complete phone / 2FA if asked.
6. If Google shows “This app isn’t verified”, click **Advanced**, then
   continue to the app.
7. **Channel picker:** choose **GoGo Smart Kids**. Do not pick Naveen Daily.
8. Tick all requested scopes and click **Continue**.
9. The browser should land on `http://localhost:8765/`. Leave the script
   running until it confirms the channel id `UCPuF9N6npxcGVcYZUfb4e4w`.

If the script says “Wrong channel”, you picked the other Brand Channel.
Run it again and select GoGo Smart Kids.

The script writes the refresh token to `.secrets/yt_refresh_token` and
**does not print it**. `.secrets/` is gitignored.

## Store secrets on this repo

```bash
gh secret set YT_REFRESH_TOKEN --repo coolnaveen99/gogo-smart-kids < .secrets/yt_refresh_token
# client id + secret: same values as Naveen Daily, set from the JSON file, not from chat
```

Also set `YT_CLIENT_ID` and `YT_CLIENT_SECRET` on this repo (see the
script’s closing instructions). Never paste token values into the README,
an issue, or a chat.

## After the first pilot is approved

Uploads are **private** and `selfDeclaredMadeForKids` is **true**. Nothing
is published automatically. When you are happy with a private video, change
it to public in YouTube Studio, or set `YOUTUBE_PRIVACY_STATUS=public` and `YOUTUBE_PUBLISH_APPROVED=1` for a later run.
