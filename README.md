# AI Lead Intake for Service Businesses

**Every website inquiry is saved, sorted by AI, answered within a minute, and flagged to the owner on Slack.**

> Demo project for a fictional business, *Sparkle & Co. Cleaning*. Adapting it to a real business means editing one config file.

![Demo: a lead is submitted, the Slack alert arrives, and the row lands in the Sheet already categorized](docs/demo.gif)

**Try it live:** https://lead-intake-ai.onrender.com *(limited to 15 requests a day, see [Abuse protection](#abuse-protection))*

## What it does for a business

- **No lead goes unanswered.** The customer gets a confirmation email within a minute, day or night.
- **Leads are sorted.** Claude tags each one by service type and urgency, and flags spam.
- **The owner sees what matters.** A Slack alert shows urgency, a one-line summary and a link to the lead sheet.
- **No lead is lost.** If the AI, email or Sheets is down, the other steps still run. If the Sheet write fails, the Slack alert carries the full message.

## Screenshots

![Lead sheet: every inquiry categorized, rated for urgency and summarized by Claude](docs/screens/sheet.png)

| The form | The owner's Slack alert |
|---|---|
| ![Lead form](docs/screens/form.png) | ![Slack alerts, including a prompt-injection attempt flagged as spam](docs/screens/slack.png) |

**The customer's auto-reply.** A fixed template per category, so nothing a visitor types can change what gets emailed:

![Auto-reply email](docs/screens/email.png)

## How it works

```mermaid
flowchart LR
    A[Website form] -->|Turnstile + rate limits| B[FastAPI]
    B --> C{Claude Haiku 5.5<br/>category · urgency · spam · summary}
    C -->|not spam| D[Auto-reply email<br/>fixed template per category]
    C --> E[(Google Sheet<br/>lead CRM)]
    C --> F[Slack alert to owner]
```

| Sheet columns | |
|---|---|
| timestamp, name, email, phone, service, message | from the form |
| category, urgency, summary | from Claude |
| replied | Y/N |

## Adapt it for your business

Edit **`business.toml`**:
- business name and the email subject line
- lead categories, each with its own pre-written reply
- daily cap and per-IP limit

Claude reads the categories from that file automatically, so no code changes are needed. To change form fields, edit `templates/form.html` and the `lead()` route in `app.py`.

## Setup (about 40 minutes, all free tiers)

1. `git clone` this repo, then run `uv venv && uv pip install -r requirements.txt`.
2. `cp .env.example .env`.
3. **Anthropic:** create an API key and set a **monthly spend limit** in the Console. Put the key in `ANTHROPIC_API_KEY`.
4. **Google Sheets:**
   1. Create a Google Cloud project, enable the *Google Sheets API*, and create a service account with a JSON key.
   2. Paste the whole JSON file, as one line, into `GOOGLE_SA_JSON`.
   3. Create a blank Sheet, share it with the service account's `client_email` as Editor, and put the Sheet's ID in `SHEET_ID`. The header row is added automatically.
5. **Gmail (sent through Gmail's API, because Render's free plan blocks SMTP):**
   1. In the same Google Cloud project, enable the *Gmail API*.
   2. Under *Google Auth Platform*, set up the consent screen (External) and **publish** it. Apps left in Testing mode get tokens that expire after 7 days.
   3. Create an OAuth client of type *Desktop app* and put its ID and secret in `GMAIL_CLIENT_ID` and `GMAIL_CLIENT_SECRET`. Put the sending address in `GMAIL_USER`.
   4. Run `uv run --env-file .env python get_gmail_token.py`, sign in as that Gmail account, and it saves `GMAIL_REFRESH_TOKEN` to `.env`.
6. **Slack:** create an app, enable Incoming Webhooks, and put the webhook URL in `SLACK_WEBHOOK_URL`.
7. **Run locally:** `uv run --env-file .env uvicorn app:app`, then open http://localhost:8000. The Cloudflare test keys in `.env.example` always pass.
8. **Fill with sample data:** `uv run python seed.py you@gmail.com` sends 10 fake leads. The replies go to `you+lead1@gmail.com` and so on.
9. **Deploy:** on Render, create a New Blueprint from this repo (it reads `render.yaml`) and fill in the env vars in the dashboard.
10. **Production Turnstile:** in the Cloudflare dashboard, go to Turnstile, add a widget for your Render domain, and swap the test keys for the real ones.

Run the tests with `uv run pytest`. They're fully offline, with every external service stubbed.

## Abuse protection

This runs as a public demo, so it assumes visitors will try to abuse it.

| Threat | Defense |
|---|---|
| Running up the API bill | **15 leads per day total**, counted from the Sheet so restarts don't reset it, plus a hard spend limit on the API key |
| Bots and scripts | Cloudflare Turnstile verified on the server, a hidden honeypot field, and 3 requests per hour per IP |
| Using the form to spam someone else | One auto-reply per email address per day, and replies are fixed templates |
| Prompt injection | Claude only picks a category and urgency from a fixed list; it never writes the outgoing email |
| Email header injection | stdlib `EmailMessage` rejects line breaks in headers; the first name is checked against an allow-list pattern |
| Formula injection in Sheets | Rows are written with `value_input_option="RAW"` |
| Slack @channel or link injection | Lead text is escaped |
| Leaked secrets | Everything comes from env vars and the app refuses to start without them; nothing is hardcoded and `.env` is gitignored |

## Cost

Claude Haiku 5.5 at low effort costs a fraction of a cent per lead. Everything else runs on free tiers: Render, Google Sheets, Gmail, Slack and Turnstile.

## Stack

Python 3.12 · FastAPI · Anthropic SDK (structured outputs) · gspread · Gmail API · Slack webhooks · Cloudflare Turnstile · Render
