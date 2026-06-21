from datetime import timedelta

import pytest

from app import repo
from app.db import engine, init_db
from app.models import Base

TG_ID = 777000111


@pytest.fixture(autouse=True)
async def clean_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await init_db()
    yield
    await engine.dispose()


async def test_payment_idempotency():
    await repo.upsert_user(TG_ID, "tester")
    first = await repo.record_payment("pay-1", TG_ID, "499.00", "succeeded", {})
    replay = await repo.record_payment("pay-1", TG_ID, "499.00", "succeeded", {})
    assert first is True
    assert replay is False


async def test_new_subscription_runs_30_days():
    await repo.upsert_user(TG_ID, "tester")
    sub = await repo.extend_subscription(TG_ID, 30, "pay-1")
    assert sub.status == "active"
    assert sub.expires_at - sub.paid_at == timedelta(days=30)
    assert await repo.active_sub(TG_ID) is not None


async def test_early_renewal_stacks_days():
    await repo.upsert_user(TG_ID, "tester")
    first = await repo.extend_subscription(TG_ID, 30, "pay-1")
    renewed = await repo.extend_subscription(TG_ID, 30, "pay-2")
    assert renewed.id == first.id  # extended in place, not a second row
    assert renewed.expires_at == first.expires_at + timedelta(days=30)


async def test_expired_sub_is_not_active_and_gets_kick_listed():
    await repo.upsert_user(TG_ID, "tester")
    sub = await repo.extend_subscription(TG_ID, 30, "pay-1")
    # force-expire it
    from sqlalchemy import update

    from app.db import SessionLocal
    from app.models import Subscription

    async with SessionLocal() as s:
        await s.execute(
            update(Subscription)
            .where(Subscription.id == sub.id)
            .values(expires_at=sub.paid_at - timedelta(seconds=1))
        )
        await s.commit()

    assert await repo.active_sub(TG_ID) is None
    expired = await repo.expired_active_subs()
    assert [e.id for e in expired] == [sub.id]

    await repo.mark_sub(sub.id, "kicked")
    assert await repo.expired_active_subs() == []
