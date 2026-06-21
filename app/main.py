"""Entrypoint: runs the Telegram bot (long polling), the webhook web server,
and the expiry kicker in one process."""

import asyncio
import logging

import uvicorn

from app.bot.handlers import router
from app.bot.kicker import kicker_loop
from app.bot.poller import poller_loop
from app.config import settings
from app.db import init_db
from app.tg import bot, dp
from app.web import app as web_app

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


async def main() -> None:
    await init_db()
    dp.include_router(router)

    server = uvicorn.Server(
        uvicorn.Config(
            web_app, host=settings.web_host, port=settings.web_port, log_level="info"
        )
    )

    tasks = [dp.start_polling(bot), server.serve(), kicker_loop()]
    if settings.payment_provider == "tochka" and settings.poll_interval > 0:
        tasks.append(poller_loop())

    await asyncio.gather(*tasks)


if __name__ == "__main__":
    asyncio.run(main())
