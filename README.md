# tg-paywall-bot

Telegram bot for paid access to a private channel. Payments via **Tochka Bank** or
**YooKassa** acquiring: bank webhooks are **RS256-verified against the issuer's
JWK** before any payment is trusted, payments are recorded idempotently, and
channel access is granted through Telegram join-request approval (forwarded
invite links don't leak access).

**Stack:** Python 3.12 · aiogram 3 · FastAPI · SQLAlchemy 2 (async) · asyncpg · PostgreSQL · Docker

## Run
```bash
uv sync
cp .env.example .env          # fill BOT_TOKEN, CHANNEL_ID, provider creds
uv run python -m app.main
```

Bot must be an **admin** of the private channel (invite + ban rights). Cloud
deploy notes: [`deploy/AMVERA.md`](deploy/AMVERA.md).
