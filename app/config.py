from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Telegram
    bot_token: str
    channel_id: int  # e.g. -1001234567890, bot must be admin with invite+ban rights

    # Payment provider: "tochka" | "yookassa"
    payment_provider: str = "tochka"
    return_url: str = "https://t.me/"  # where the customer lands after payment

    # Tochka Bank (интернет-эквайринг, https://developers.tochka.com)
    tochka_api_token: str = ""  # JWT issued in Точка ЛК
    tochka_customer_code: str = ""  # GET /open-banking/v1.0/customers
    tochka_merchant_id: str = ""  # GET /acquiring/v1.0/retailers; optional if one retail point
    tochka_client_id: str = ""  # for webhook subscription management
    tochka_jwk_url: str = "https://enter.tochka.com/doc/openapi/static/keys/public"

    # YooKassa (kept as alternative provider)
    yookassa_shop_id: str = ""
    yookassa_secret_key: str = ""

    # Subscription plan (single plan, v1)
    sub_price_rub: str = "499.00"
    sub_days: int = 30
    sub_description: str = "Подписка на канал, 30 дней"

    # 54-ФЗ receipts: when enabled, the bot asks for the buyer's email before
    # payment and the receipt is fiscalized by the connected касса.
    # Tochka → /acquiring/v1.0/payments_with_receipt; YooKassa → receipt block.
    receipt_enabled: bool = True
    receipt_vat_code: int = 1  # YooKassa numeric vat code (1 = без НДС)
    # Tochka receipt requisites — the ИП's actual tax regime.
    # taxSystemCode: osn | usn_income | usn_income_outcome | esn | patent
    # vat_type: none | vat0 | vat5 | vat7 | vat10 | vat20 | ...
    tochka_tax_system_code: str = "usn_income"
    tochka_vat_type: str = "none"

    # Infra
    database_url: str = "postgresql+asyncpg://adi:localdev@localhost:5433/tg_paywall"
    # Amvera managed Postgres requires SSL; set DB_SSL=true there. Local PG: false.
    db_ssl: bool = False
    web_host: str = "0.0.0.0"
    web_port: int = 8080

    # How often the expiry kicker runs, seconds
    kicker_interval: int = 600

    # Tochka payment poller (alternative to webhook). 0 disables it.
    poll_interval: int = 20


settings = Settings()
