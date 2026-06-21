"""Payment → access pipeline, shared by both payment providers."""

import logging

from app import repo
from app.config import settings
from app.tg import bot

log = logging.getLogger(__name__)


async def grant_access(
    telegram_id: int,
    provider: str,
    provider_payment_id: str,
    amount: str,
    raw_payload: dict,
    days: int | None = None,
) -> bool:
    """Record the payment and grant channel access. Idempotent: re-delivery of
    the same provider payment id is a no-op. Returns True if access was granted
    by this call."""
    first_time = await repo.record_payment(
        provider_payment_id=provider_payment_id,
        telegram_id=telegram_id,
        amount=amount,
        status="succeeded",
        raw_payload=raw_payload,
        provider=provider,
    )
    if not first_time:
        log.info("payment %s already processed, skipping", provider_payment_id)
        return False

    sub = await repo.extend_subscription(
        telegram_id, days or settings.sub_days, provider_payment_id
    )

    # Join-request link: the user still passes the chat_join_request check,
    # so a forwarded link can't leak access.
    invite = await bot.create_chat_invite_link(
        settings.channel_id, creates_join_request=True
    )
    await bot.send_message(
        telegram_id,
        "Оплата получена ✅\n"
        f"Подписка активна до <b>{sub.expires_at:%d.%m.%Y %H:%M} UTC</b>.\n\n"
        f"Вступить в канал: {invite.invite_link}",
    )
    log.info(
        "granted access to %s (%s payment %s)",
        telegram_id,
        provider,
        provider_payment_id,
    )
    return True


async def process_yookassa_payment(payment: dict) -> None:
    """Takes a *verified* YooKassa payment object (fetched over API, not the
    raw webhook body)."""
    metadata = payment.get("metadata") or {}
    if "telegram_id" not in metadata:
        log.error("payment %s has no telegram_id metadata, skipping", payment["id"])
        return
    await grant_access(
        telegram_id=int(metadata["telegram_id"]),
        provider="yookassa",
        provider_payment_id=payment["id"],
        amount=payment["amount"]["value"],
        raw_payload=payment,
        days=int(metadata.get("sub_days", settings.sub_days)),
    )


async def process_tochka_webhook(claims: dict) -> None:
    """Takes *signature-verified* claims of a Tochka webhook JWT."""
    if claims.get("webhookType") != "acquiringInternetPayment":
        log.info("ignoring tochka webhook type %s", claims.get("webhookType"))
        return
    status = claims.get("status")
    if status != "APPROVED":  # AUTHORIZED = pre-auth hold, we don't use it
        log.info("ignoring tochka payment status %s", status)
        return

    order = await repo.find_order(
        order_id=claims.get("paymentLinkId"),
        operation_id=claims.get("operationId"),
    )
    if order is None:
        log.error(
            "tochka payment with unknown order: paymentLinkId=%s operationId=%s",
            claims.get("paymentLinkId"),
            claims.get("operationId"),
        )
        return

    granted = await grant_access(
        telegram_id=order.telegram_id,
        provider="tochka",
        provider_payment_id=claims.get("operationId") or order.id,
        amount=str(claims.get("amount", "")),
        raw_payload=claims,
    )
    if granted:
        await repo.mark_order(order.id, "paid")
