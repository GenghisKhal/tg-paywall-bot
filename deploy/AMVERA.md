# Deploying tg-paywall-bot to Amvera Cloud

Amvera is a managed PaaS: push code via git, it builds the Docker image and runs
it; PostgreSQL is a managed add-on. The bot uses polling, so no open ports.

Already in the repo: `Dockerfile` (Python 3.12 + uv), `amvera.yml` (build config,
health-check on 8080), and `app/db.py` honours `DB_SSL=true` for managed Postgres.

## 1. Managed PostgreSQL
Panel: **Создать проект → База данных → PostgreSQL**. Save the database name,
user, and password; copy the internal RW host (`amvera-<username>-cnpg-<db>-rw`).

## 2. Application
**Создать проект → Приложение** → connect this git repo → environment **Docker**
(Amvera auto-detects `amvera.yml` + `Dockerfile`).

## 3. Environment variables (Secrets)
Set these in the app's **Secrets** panel (never in a committed file — `.env` is
gitignored). Use the same values as your local `.env`, plus the two Amvera lines:

```
BOT_TOKEN              = <from @BotFather>
CHANNEL_ID             = <-100... private channel id>
PAYMENT_PROVIDER       = tochka
RETURN_URL             = https://t.me/<your_bot_username>
TOCHKA_API_TOKEN       = <JWT from Точка ЛК>
TOCHKA_CUSTOMER_CODE   = <your customer code>
TOCHKA_MERCHANT_ID     = <your merchant id>
TOCHKA_CLIENT_ID       = <your client id>
SUB_PRICE_RUB          = 499.00
SUB_DAYS               = 30

# --- Amvera-specific ---
DB_SSL                 = true
DATABASE_URL           = postgresql+asyncpg://<db_user>:<db_pass>@amvera-<username>-cnpg-<db>-rw:5432/<db_name>
```

## 4. Deploy
```bash
git remote add amvera https://git.amvera.ru/<username>/<app-name>
git push amvera main:master      # rebuild + redeploy
```
Watch the panel logs for `Run polling for bot @<your_bot>`.

## 5. Verify
- Send `/start` to the bot — it should respond.
- `/health` serves on 8080 (Amvera's health check). Tables auto-create on first boot.

## Notes
- **One instance only** — Telegram allows a single long-polling consumer per token.
- **Webhooks later:** Amvera gives a public HTTPS URL, so you can register the
  Tochka webhook (`/tochka/webhook`) and drop the poller — once your token has
  `ManageWebhookData` consent.
