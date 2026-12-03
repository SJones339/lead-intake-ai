"""Post fake_leads.json to a LOCAL server (Turnstile test keys) to fill the Sheet for screenshots.

    uv run --env-file .env uvicorn app:app      # in one terminal
    python seed.py you@gmail.com                 # replies go to you+lead1@gmail.com, ... (plus-addressing)
"""

import json
import sys

import httpx

inbox = sys.argv[1] if len(sys.argv) > 1 else "lead@example.com"
user, domain = inbox.split("@")
leads = json.load(open("fake_leads.json"))

for i, lead in enumerate(leads, 1):
    r = httpx.post(
        "http://localhost:8000/lead",
        data={**lead, "email": f"{user}+lead{i}@{domain}", "cf-turnstile-response": "XXXX.DUMMY.TOKEN.XXXX"},
        headers={"cf-connecting-ip": f"10.0.0.{i}"},  # only works locally; Cloudflare overwrites this in prod
    )
    print(i, r.status_code, lead["name"])
