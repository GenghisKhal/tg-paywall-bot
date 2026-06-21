"""Periodic task: remove members whose subscription expired."""

import asyncio
import logging

from aiogram.exceptions import TelegramAPIError

from app import repo
from app.config import settings
from app.tg import bot

log = logging.getLogger(__name__)


async def kick_expired_once() -> int:
    subs = await repo.expired_active_subs()
    kicked = 0
    for sub in subs:
        try:
            await bot.ban_chat_member(settings.channel_id, sub.telegram_id)
            # unban immediately = "kick": they can rejoin after paying again;
            # without this the user stays banned forever and renewal breaks
            await bot.unban_chat_member(settings.channel_id, sub.telegram_id)
        except TelegramAPIError:
            log.exception("failed to kick %s", sub.telegram_id)
            continue
        await repo.mark_sub(sub.id, "kicked")
        kicked += 1
        try:
            await bot.send_message(
                sub.telegram_id,
                "Срок подписки истёк, доступ к каналу закрыт.\n"
                "Продлить: /start",
            )
        except TelegramAPIError:
            pass  # blocked the bot — access is revoked either way
    if kicked:
        log.info("kicked %d expired member(s)", kicked)
    return kicked


async def kicker_loop() -> None:
    while True:
        try:
            await kick_expired_once()
        except Exception:
            log.exception("kicker iteration failed")
        await asyncio.sleep(settings.kicker_interval)
