"""FastAPI app: payment webhook receivers.

Security model per provider:
- Tochka: the webhook body IS a JWT signed RS256 by the bank — we verify the
  signature against the bank's published JWK before trusting anything.
- YooKassa: notifications are unsigned, so the body is only a hint; we
  re-fetch the payment by id over the authenticated API and act on that.
"""

import logging

import jwt as pyjwt
from fastapi import FastAPI, Request, Response

from app import service, tochka_client, yookassa_client

log = logging.getLogger(__name__)
app = FastAPI(title="tg-paywall-bot webhooks")


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.post("/tochka/webhook")
async def tochka_webhook(request: Request) -> Response:
    token = (await request.body()).decode("utf-8", errors="replace").strip()
    try:
        claims = await tochka_client.verify_webhook(token)
    except pyjwt.InvalidTokenError:
        log.warning("tochka webhook with invalid signature, rejecting")
        return Response(status_code=400)

    await service.process_tochka_webhook(claims)
    # always 200 on verified payloads, otherwise the bank retries 30 times
    return Response(status_code=200)


@app.post("/yookassa/webhook")
async def yookassa_webhook(request: Request) -> Response:
    try:
        payload = await request.json()
    except Exception:
        return Response(status_code=400)

    event = payload.get("event")
    payment_id = (payload.get("object") or {}).get("id")
    if not payment_id:
        return Response(status_code=400)

    if event != "payment.succeeded":
        log.info("ignoring event %s for %s", event, payment_id)
        return Response(status_code=200)

    # Never trust the unsigned body — verify against the API.
    payment = await yookassa_client.get_payment(payment_id)
    if payment.get("status") == "succeeded":
        await service.process_yookassa_payment(payment)
    else:
        log.warning(
            "webhook claimed success but API says %s for %s",
            payment.get("status"),
            payment_id,
        )
    return Response(status_code=200)
