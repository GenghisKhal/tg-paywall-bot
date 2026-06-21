import os

# Must be set before any `app.*` import — config.Settings() reads env at import time.
os.environ.setdefault("BOT_TOKEN", "123456:TEST-token")
os.environ.setdefault("CHANNEL_ID", "-1001234567890")
os.environ.setdefault("YOOKASSA_SHOP_ID", "test-shop")
os.environ.setdefault("YOOKASSA_SECRET_KEY", "test-key")
os.environ.setdefault(
    "DATABASE_URL", "postgresql+asyncpg://adi:localdev@localhost:5433/tg_paywall_test"
)
