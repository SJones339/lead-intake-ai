"""One-time setup: lets the app send email through Gmail's API (Render's free plan blocks SMTP).

    uv run --env-file .env python get_gmail_token.py

Needs GMAIL_CLIENT_ID and GMAIL_CLIENT_SECRET in .env. Opens your browser to sign in to Google,
then saves GMAIL_REFRESH_TOKEN into .env. The token is never printed.
"""

import http.server
import os
import pathlib
import re
import secrets
import urllib.parse
import webbrowser

import httpx

CLIENT_ID, CLIENT_SECRET = os.environ["GMAIL_CLIENT_ID"], os.environ["GMAIL_CLIENT_SECRET"]
state = secrets.token_urlsafe(16)  # proves the browser redirect came from this sign-in
result: dict[str, str] = {}


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        result.update({k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).items()})
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write("Done. Close this tab and go back to Terminal.".encode())

    def log_message(self, *args):
        pass


server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
redirect_uri = f"http://127.0.0.1:{server.server_port}"
webbrowser.open("https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
    "client_id": CLIENT_ID, "redirect_uri": redirect_uri, "response_type": "code", "state": state,
    "scope": "https://www.googleapis.com/auth/gmail.send", "access_type": "offline", "prompt": "consent",
}))
print("Your browser opened a Google sign-in page. Finish it there, then come back here.")
while "code" not in result and "error" not in result:  # skip stray requests like /favicon.ico
    server.handle_request()

if "error" in result or result.get("state") != state:
    raise SystemExit(f"Sign-in failed: {result.get('error', 'state mismatch')}")
resp = httpx.post("https://oauth2.googleapis.com/token", timeout=20, data={
    "code": result["code"], "client_id": CLIENT_ID, "client_secret": CLIENT_SECRET,
    "redirect_uri": redirect_uri, "grant_type": "authorization_code",
})
resp.raise_for_status()
token = resp.json().get("refresh_token")
if not token:
    raise SystemExit("Google didn't return a refresh token. Run this again.")

env = pathlib.Path(".env")
text = env.read_text()
line = f"GMAIL_REFRESH_TOKEN={token}"
text = re.sub(r"(?m)^GMAIL_REFRESH_TOKEN=.*$", lambda m: line, text) if "GMAIL_REFRESH_TOKEN=" in text else text.rstrip() + "\n" + line + "\n"
env.write_text(text)
print("Saved GMAIL_REFRESH_TOKEN to .env. You're done with this step.")
