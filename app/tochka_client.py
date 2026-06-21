"""Async client for Tochka Bank internet acquiring (https://developers.tochka.com).

Flow:
  1. create_payment() registers an Order row (our uuid = paymentLinkId) and
     calls POST /acquiring/v1.0/payments → customer pays by card or СБП.
  2. Tochka POSTs a webhook: the body is a JWT signed RS256 by the bank.
     verify_webhook() checks the signature against the bank's published JWK.
  3. The decoded claims carry operationId/paymentLinkId/status — web.py maps
     them back to the Telegram user via the orders table.
"""

import logging
import uuid

import httpx
import jwt as pyjwt

from app import repo
from app.config import settings

API = "https://enter.tochka.com/uapi"

log = logging.getLogger(__name__)


def _headers() -> dict:
    return {"Authorization": f"Bearer {settings.tochka_api_token}"}


async def create_payment(telegram_id: int, email: str | None = None) -> dict:
    """Create a payment link for the single plan. Returns
    {"order_id", "payment_link", "operation_id"}.

    With receipt_enabled, posts to the fiscalized endpoint (payments_with_receipt)
    so the connected касса issues a 54-ФЗ чек — this requires the buyer's email.
    """
    order_id = str(uuid.uuid4())
    await repo.create_order(order_id, telegram_id)

    data: dict = {
        "customerCode": settings.tochka_customer_code,
        "amount": settings.sub_price_rub,
        "purpose": settings.sub_description,
        "paymentMode": ["sbp", "card"],
        "redirectUrl": settings.return_url,
        "paymentLinkId": order_id,  # comes back in the webhook → maps to telegram_id
    }
    if settings.tochka_merchant_id:
        data["merchantId"] = settings.tochka_merchant_id

    if settings.receipt_enabled:
        if not email:
            raise ValueError("receipt_enabled requires the buyer's email")
        # the receipt endpoint types amount as a number, not a string
        amount = float(settings.sub_price_rub)
        data["amount"] = amount
        data["taxSystemCode"] = settings.tochka_tax_system_code
        data["Client"] = {"email": email}
        data["Items"] = [
            {
                "name": settings.sub_description,
                "amount": amount,  # price per unit
                "quantity": 1,
                "vatType": settings.tochka_vat_type,
                "paymentMethod": "full_payment",
                "paymentObject": "service",
            }
        ]
        path = "/acquiring/v1.0/payments_with_receipt"
    else:
        path = "/acquiring/v1.0/payments"

    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            f"{API}{path}", json={"Data": data}, headers=_headers()
        )
        resp.raise_for_status()
        body = resp.json()["Data"]

    operation_id = body["operationId"]
    await repo.set_order_operation(order_id, operation_id)
    return {
        "order_id": order_id,
        "operation_id": operation_id,
        "payment_link": body["paymentLink"],
    }


async def get_payment(operation_id: str) -> dict:
    """Fetch operation info; returns the operation dict (with `status`)."""
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.get(
            f"{API}/acquiring/v1.0/payments/{operation_id}", headers=_headers()
        )
        resp.raise_for_status()
        data = resp.json()["Data"]
    # the API wraps the operation in a list under "Operation"
    if isinstance(data.get("Operation"), list) and data["Operation"]:
        return data["Operation"][0]
    return data


# --- webhook signature verification -----------------------------------------

_public_key = None  # cached bank key; process lifetime is fine


async def _bank_public_key():
    global _public_key
    if _public_key is None:
        import json

        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(settings.tochka_jwk_url)
            resp.raise_for_status()
        jwk = resp.json()
        if "keys" in jwk:  # JWKS wrapper
            jwk = jwk["keys"][0]
        _public_key = pyjwt.algorithms.RSAAlgorithm.from_jwk(json.dumps(jwk))
    return _public_key


async def verify_webhook(token: str) -> dict:
    """Verify the RS256 JWT webhook body and return its claims.
    Raises jwt.InvalidTokenError on bad signature/format."""
    key = await _bank_public_key()
    return pyjwt.decode(token, key=key, algorithms=["RS256"])
