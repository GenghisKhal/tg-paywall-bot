from unittest.mock import AsyncMock, patch

import pytest

from app import repo
from app.bot import poller
from app.db import engine, init_db
from app.models import Base

TG_ID = 777000333


@pytest.fixture(autouse=True)
async def clean_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await init_db()
    yield
    await engine.dispose()


async def _make_pending_order(order_id: str, op_id: str) -> None:
    await repo.upsert_user(TG_ID, "tester")
    await repo.create_order(order_id, TG_ID)
    await repo.set_order_operation(order_id, op_id)


async def test_poll_grants_on_approved():
    await _make_pending_order("ord-1", "op-1")
    with (
        patch("app.bot.poller.tochka_client.get_payment", new=AsyncMock(
            return_value={"status": "APPROVED", "amount": 499.0})),
        patch("app.service.bot") as bot,
    ):
        bot.create_chat_invite_link = AsyncMock(
            return_value=type("L", (), {"invite_link": "https://t.me/+x"})()
        )
        bot.send_message = AsyncMock()
        await poller.poll_once()
        await poller.poll_once()  # order now 'paid' → not re-fetched, no double grant
        assert bot.send_message.await_count == 1

    assert (await repo.active_sub(TG_ID)) is not None
    assert (await repo.find_order(order_id="ord-1")).status == "paid"


async def test_poll_drops_expired():
    await _make_pending_order("ord-2", "op-2")
    with patch("app.bot.poller.tochka_client.get_payment", new=AsyncMock(
        return_value={"status": "EXPIRED"})):
        await poller.poll_once()
    assert (await repo.find_order(order_id="ord-2")).status == "expired"
    assert (await repo.active_sub(TG_ID)) is None


async def test_poll_leaves_pending_untouched():
    await _make_pending_order("ord-3", "op-3")
    with patch("app.bot.poller.tochka_client.get_payment", new=AsyncMock(
        return_value={"status": "CREATED"})):
        await poller.poll_once()
    assert (await repo.find_order(order_id="ord-3")).status == "pending"
