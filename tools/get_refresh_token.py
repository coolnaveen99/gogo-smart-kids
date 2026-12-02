#!/usr/bin/env python3
"""Print a Google OAuth URL, wait for the localhost redirect, and save a refresh token.

NEVER prints the token, client secret, or access token.

Usage (on a computer where you can open a browser to http://localhost:8765/):

  python tools/get_refresh_token.py /path/to/client_secret.json

Sign in as tnavkum@gmail.com and pick the GoGo Smart Kids brand channel.
See docs/youtube-oauth.md.
"""
from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECRETS = ROOT / ".secrets"
CHANNEL_ID = "UCPuF9N6npxcGVcYZUfb4e4w"
CHANNEL_TITLE = "GoGo Smart Kids"
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]
PORT = 8765


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Save a GoGo Smart Kids YouTube refresh token without printing it.")
    parser.add_argument("client_secret", type=Path, help="Desktop OAuth client JSON from Google Cloud Console")
    args = parser.parse_args(argv)
    path = args.client_secret
    if not path.exists():
        raise SystemExit(f"File not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if "installed" not in data and "web" not in data:
        raise SystemExit("Use a Desktop app OAuth client JSON from Google Cloud Console.")

    try:
        from google.auth.transport.requests import Request
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError:
        raise SystemExit("Missing packages. Run: pip install -r requirements.txt")

    flow = InstalledAppFlow.from_client_secrets_file(str(path), SCOPES)
    print("=== GoGo Smart Kids YouTube authorization ===")
    print()
    print("1. Open the URL that appears next in a desktop browser.")
    print("2. Sign in as tnavkum@gmail.com (the Google account that owns the brand channel).")
    print("3. If Google asks which YouTube channel, pick **GoGo Smart Kids** — not Naveen Daily.")
    print("4. If you see 'This app isn't verified', click Advanced, then continue to the app.")
    print("5. Tick every requested permission, then Continue.")
    print("6. The browser should return to http://localhost:8765/ — leave this script running until then.")
    print()
    creds = flow.run_local_server(
        port=PORT,
        open_browser=False,
        prompt="consent",
        access_type="offline",
        authorization_prompt_message="Authorization URL:\n{url}\n",
    )
    if not creds.refresh_token:
        raise SystemExit(
            "No refresh token was returned. Remove access for this app at "
            "https://myaccount.google.com/permissions and run this again."
        )

    youtube = build("youtube", "v3", credentials=creds, cache_discovery=False)
    items = youtube.channels().list(part="id,snippet", mine=True).execute().get("items") or []
    if not items:
        raise SystemExit("Signed in, but no YouTube channel is attached to this token.")
    item = items[0]
    cid = item["id"]
    title = item["snippet"]["title"]
    handle = item["snippet"].get("customUrl") or ""
    print()
    print(f"Signed-in channel: {title} {handle} ({cid})")
    if cid != CHANNEL_ID:
        raise SystemExit(
            f"Wrong channel. Expected {CHANNEL_TITLE} ({CHANNEL_ID}). "
            "Run this again and, on the Google account chooser / YouTube channel picker, "
            "select GoGo Smart Kids — not Naveen Daily."
        )

    SECRETS.mkdir(parents=True, exist_ok=True)
    token_path = SECRETS / "yt_refresh_token"
    token_path.write_text(creds.refresh_token, encoding="utf-8")
    os.chmod(token_path, stat.S_IRUSR | stat.S_IWUSR)
    # Store client id only (not secret) so the operator can confirm which client was used.
    (SECRETS / "yt_client_id.txt").write_text(creds.client_id or "", encoding="utf-8")
    os.chmod(SECRETS / "yt_client_id.txt", stat.S_IRUSR | stat.S_IWUSR)
    print()
    print(f"Refresh token saved to {token_path} (file mode 600). It is not printed.")
    print("Put it in GitHub Actions without echoing the value:")
    print()
    print("  gh secret set YT_REFRESH_TOKEN --repo coolnaveen99/gogo-smart-kids < .secrets/yt_refresh_token")
    print("  gh secret set YT_CLIENT_ID --repo coolnaveen99/gogo-smart-kids --body \"$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))[\"installed\"][\"client_id\"])' /path/to/client_secret.json)\"")
    print("  gh secret set YT_CLIENT_SECRET --repo coolnaveen99/gogo-smart-kids < <(python -c 'import json,sys; print(json.load(open(sys.argv[1]))[\"installed\"][\"client_secret\"], end=\"\")' /path/to/client_secret.json)")
    print()
    print("Reuse the existing Desktop OAuth client from the naveen-daily-shorts Google Cloud project if you want.")
    print("The refresh token must be new, and the channel picked must be GoGo Smart Kids.")
    print("Do not reuse the Naveen Daily YT_REFRESH_TOKEN.")
    print(".secrets/ is gitignored. Never commit it, paste a token into chat, or print it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
