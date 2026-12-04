"""Public lead form. Abuse checks run before any paid call (Claude, email)."""

import logging
import os
import re
import threading
import time
from collections import defaultdict, deque
from pathlib import Path

import httpx
from fastapi import BackgroundTasks, FastAPI, Form, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

import pipeline

logging.basicConfig(level=logging.INFO)
for noisy in ("httpx", "httpx2"):  # their INFO lines print full URLs, which would leak the Slack webhook
    logging.getLogger(noisy).setLevel(logging.WARNING)

REQUIRED = ["ANTHROPIC_API_KEY", "GOOGLE_SA_JSON", "SHEET_ID", "GMAIL_USER", "GMAIL_CLIENT_ID",
            "GMAIL_CLIENT_SECRET", "GMAIL_REFRESH_TOKEN",
            "SLACK_WEBHOOK_URL", "TURNSTILE_SITE_KEY", "TURNSTILE_SECRET"]
if missing := [k for k in REQUIRED if not os.environ.get(k)]:
    raise SystemExit(f"Missing required env vars: {', '.join(missing)}")

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")  # autoescape on for .html

CSP = ("default-src 'self'; script-src https://challenges.cloudflare.com; "
       "frame-src https://challenges.cloudflare.com; style-src 'self' 'unsafe-inline'; "
       "form-action 'self'; frame-ancestors 'none'; base-uri 'none'")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.update({"Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff",
                         "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY",
                         "Strict-Transport-Security": "max-age=31536000"})
    return resp


def page(request: Request, state: str, status: int = 200) -> HTMLResponse:
    return templates.TemplateResponse(request, "form.html", status_code=status, context={
        "state": state, "biz": pipeline.BIZ, "site_key": os.environ["TURNSTILE_SITE_KEY"]})


# ---------- abuse checks ----------

def client_ip(request: Request) -> str:
    # Render sits behind Cloudflare, which overwrites CF-Connecting-IP, so clients can't fake it there.
    # Off Cloudflare this header is spoofable; that's acceptable because the daily cap, not this, bounds cost.
    return request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "unknown")


def turnstile_ok(token: str, ip: str) -> bool:
    if not token:
        return False
    try:
        r = httpx.post("https://challenges.cloudflare.com/turnstile/v0/siteverify", timeout=10,
                       data={"secret": os.environ["TURNSTILE_SECRET"], "response": token, "remoteip": ip})
        return r.json().get("success") is True
    except (httpx.HTTPError, ValueError):
        return False  # fail closed


_ip_lock = threading.Lock()
_ip_hits: dict[str, deque] = defaultdict(deque)


def ip_allowed(ip: str) -> bool:
    # ponytail: in-memory, resets on restart; it's a speed bump, pipeline.reserve() is the hard cap
    now = time.time()
    with _ip_lock:
        hits = _ip_hits[ip]
        while hits and now - hits[0] > 3600:
            hits.popleft()
        if len(hits) >= pipeline.BIZ["per_ip_per_hour"]:
            return False
        hits.append(now)
        return True


EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
SERVICES = {v["label"] for v in pipeline.BIZ["categories"].values()}


# ---------- routes ----------

@app.get("/", response_class=HTMLResponse)
def form(request: Request):
    return page(request, "form")


@app.post("/lead", response_class=HTMLResponse)
def lead(
    request: Request,
    background: BackgroundTasks,
    name: str = Form(..., max_length=100),
    email: str = Form(..., max_length=254),
    phone: str = Form("", max_length=30),
    service: str = Form(..., max_length=40),
    message: str = Form(..., max_length=2000),
    website: str = Form("", max_length=200),  # honeypot: hidden from humans, bots fill it
    turnstile: str = Form("", alias="cf-turnstile-response", max_length=4096),
):
    if website:
        return page(request, "thanks")  # pretend success so bots learn nothing
    ip = client_ip(request)
    if not turnstile_ok(turnstile, ip):
        return page(request, "error", 400)
    if not EMAIL_RE.fullmatch(email) or service not in SERVICES or not name.strip() or not message.strip():
        return page(request, "error", 400)
    if not ip_allowed(ip):
        return page(request, "limit", 429)
    accepted, may_reply = pipeline.reserve(email)
    if not accepted:
        return page(request, "limit", 429)
    background.add_task(pipeline.run, {"name": name.strip(), "email": email.strip(), "phone": phone.strip(),
                                       "service": service, "message": message.strip()}, may_reply)
    return page(request, "thanks")
