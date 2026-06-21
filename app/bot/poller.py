"""Tochka payment poller.

Fallback for when the API token lacks webhook-management consent (or when you
don't want to expose a public HTTPS endpoint at all). Periodically asks Tochka
for the status of every pending order and grants access on APPROVED.

Uses only the read scope (GET /acquiring/v1.0/payments/{operationId}), which an
acquiring token always has. Idempotency lives in service.grant_access, so a
payment seen by both the poller and a webhook is still granted once.
"""

import asyncio
import logging

from app import repo, service, tochka_client
from app.config import settings

log = logging.getLogger(__name__)

# Tochka operation statuses
_APPROVED = "APPROVED"
_DEAD = {"EXPIRED", "DECLINED", "ERROR", "REFUNDED"}


async def poll_once() -> None:
    orders = await repo.pending_orders()
    for order in orders:
        try:
            info = await tochka_client.get_payment(order.operation_id)
        except Exception:
            log.exception("poll: failed to fetch %s", order.operation_id)
            continue
        status = info.get("status")
        if status == _APPROVED:
            granted = await service.grant_access(
                telegram_id=order.telegram_id,
                provider="tochka",
                provider_payment_id=order.operation_id,
                amount=str(info.get("amount", "")),
                raw_payload=info,
            )
            if granted:
                await repo.mark_order(order.id, "paid")
                log.info("poll: granted access for order %s", order.id)
        elif status in _DEAD:
            await repo.mark_order(order.id, "expired")
            log.info("poll: order %s is %s, dropping", order.id, status)


async def poller_loop() -> None:
    while True:
        try:
            await poll_once()
        except Exception:
            log.exception("poller iteration failed")
        await asyncio.sleep(settings.poll_interval)
