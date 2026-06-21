# Deploying tg-paywall-bot to a VPS

The bot uses **polling** for Tochka payments, so it needs **no open ports, no
domain, no TLS** — just a VPS that stays on 24/7. Outbound HTTPS to
api.telegram.org and enter.tochka.com is all it requires.

Target: a fresh **Ubuntu 24.04** VPS (1 vCPU / 1 GB RAM is plenty). Commands
assume you SSH in as root; adjust if your provider gives a sudo user.

## 1. System packages

```bash
apt update && apt upgrade -y
apt install -y postgresql git curl
```

## 2. Dedicated user

```bash
adduser --disabled-password --gecos "" botuser
```

## 3. Postgres database

```bash
sudo -u postgres psql -c "CREATE USER botuser WITH PASSWORD 'CHANGE_ME_STRONG';"
sudo -u postgres psql -c "CREATE DATABASE tg_paywall OWNER botuser;"
```

The bot auto-creates its tables on first start (SQLAlchemy `create_all`).

## 4. Get the code + uv

```bash
# as botuser
su - botuser
curl -LsSf https://astral.sh/uv/install.sh | sh      # installs uv to ~/.local/bin
exit

# put the project at /opt (copy from your machine or git clone)
mkdir -p /opt/tg-paywall-bot
# from your LOCAL machine:
#   rsync -avz --exclude .venv --exclude .git ./tg-paywall-bot/ root@SERVER_IP:/opt/tg-paywall-bot/
chown -R botuser:botuser /opt/tg-paywall-bot

su - botuser
cd /opt/tg-paywall-bot
uv sync                                              # installs deps into .venv
exit
```

## 5. Configure `.env`

Create `/opt/tg-paywall-bot/.env` (copy `.env.example`, fill real values). The
two things that differ from local:

```ini
DATABASE_URL=postgresql+asyncpg://botuser:CHANGE_ME_STRONG@localhost:5432/tg_paywall
SUB_PRICE_RUB=499.00
```

Everything else (BOT_TOKEN, CHANNEL_ID, TOCHKA_*) is the same as your local
`.env`. Lock it down: `chown botuser:botuser .env && chmod 600 .env`.

## 6. Install the service

```bash
cp /opt/tg-paywall-bot/deploy/tg-paywall-bot.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now tg-paywall-bot
```

## 7. Verify

```bash
systemctl status tg-paywall-bot            # should be active (running)
journalctl -u tg-paywall-bot -f            # live logs: "Run polling for bot @..."
```

Send `/start` to the bot from Telegram — you should see it react in the logs.

## Operations

```bash
systemctl restart tg-paywall-bot           # after editing .env or code
journalctl -u tg-paywall-bot --since "1 hour ago"
```

Update code: rsync/pull the new files, `su - botuser -c 'cd /opt/tg-paywall-bot && uv sync'`,
then `systemctl restart tg-paywall-bot`.

## Backups (recommended for a payment bot)

Daily Postgres dump via cron:

```bash
echo '0 3 * * * postgres pg_dump tg_paywall | gzip > /var/backups/tg_paywall_$(date +\%F).sql.gz' \
  > /etc/cron.d/tg_paywall_backup
```

Keep the last ~14 days; many providers also offer snapshot backups of the whole VPS.

## Notes

- **Polling vs webhook:** this setup never opens an inbound port. If you later
  get a Tochka token with `ManageWebhookData` consent, you can switch to the
  webhook (faster grant) — then you DO need a domain + TLS (nginx/caddy reverse
  proxy to port 8080) and to register the webhook with `scripts/tochka_setup.py`.
- **Time zone:** subscription math uses UTC, so the server TZ doesn't matter.
- **Single instance only:** never run two copies against the same bot token —
  Telegram long-polling allows only one getUpdates consumer.
