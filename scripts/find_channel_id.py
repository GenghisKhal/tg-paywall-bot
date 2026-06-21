"""Print chat ids the bot can currently see (post something in the channel first).

Usage: uv run python scripts/find_channel_id.py
"""

import asyncio
import json

import httpx

from app.config import settings


async def main() -> None:
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.get(
            f"https://api.telegram.org/bot{settings.bot_token}/getUpdates",
            params={"allowed_updates": json.dumps(["channel_post", "my_chat_member"])},
        )
        resp.raise_for_status()
        updates = resp.json()["result"]

    if not updates:
        print("Апдейтов нет. Опубликуйте любой пост в канале и запустите снова.")
        return
    seen = {}
    for u in updates:
        obj = u.get("channel_post") or (u.get("my_chat_member") or {})
        chat = obj.get("chat") or {}
        if chat.get("id"):
            seen[chat["id"]] = chat.get("title", "?")
    for chat_id, title in seen.items():
        print(f"{chat_id}\t{title}")


if __name__ == "__main__":
    asyncio.run(main())
