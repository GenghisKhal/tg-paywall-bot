"""Thin async client for the YooKassa REST API.

YooKassa webhooks are NOT signed, so the webhook handler never trusts the
notification body: it re-fetches the payment by id over authenticated API
and acts on that. See web.py.
"""

import uuid

import httpx

from app.config import settings

API = "https://api.yookassa.ru/v3"


def _auth() -> tuple[str, str]:
    return (settings.yookassa_shop_id, settings.yookassa_secret_key)


async def create_payment(telegram_id: int, email: str | None) -> dict:
    """Create a one-off payment for the single 30-day plan.

    Returns the YooKassa payment object; confirmation_url is at
    ["confirmation"]["confirmation_url"].
    """
    body: dict = {
        "amount": {"value": settings.sub_price_rub, "currency": "RUB"},
        "capture": True,
        "confirmation": {"type": "redirect", "return_url": settings.return_url},
        "description": settings.sub_description,
        "metadata": {
            "telegram_id": str(telegram_id),
            "sub_days": str(settings.sub_days),
        },
    }
    if settings.receipt_enabled:
        if not email:
            raise ValueError("receipt_enabled requires a customer email")
        body["receipt"] = {
            "customer": {"email": email},
            "items": [
                {
                    "description": settings.sub_description,
                    "quantity": "1.00",
                    "amount": {"value": settings.sub_price_rub, "currency": "RUB"},
                    "vat_code": settings.receipt_vat_code,
                    "payment_subject": "service",
                    "payment_mode": "full_payment",
                }
            ],
        }

    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            f"{API}/payments",
            json=body,
            auth=_auth(),
            headers={"Idempotence-Key": str(uuid.uuid4())},
        )
        resp.raise_for_status()
        return resp.json()


async def get_payment(payment_id: str) -> dict:
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.get(f"{API}/payments/{payment_id}", auth=_auth())
        resp.raise_for_status()
        return resp.json()
