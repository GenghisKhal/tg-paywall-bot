from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.db import SessionLocal
from app.models import Order, Payment, Subscription, User


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def upsert_user(telegram_id: int, username: str | None) -> None:
    async with SessionLocal() as s:
        stmt = (
            pg_insert(User)
            .values(telegram_id=telegram_id, username=username)
            .on_conflict_do_update(
                index_elements=[User.telegram_id], set_={"username": username}
            )
        )
        await s.execute(stmt)
        await s.commit()


async def set_email(telegram_id: int, email: str) -> None:
    async with SessionLocal() as s:
        await s.execute(
            update(User).where(User.telegram_id == telegram_id).values(email=email)
        )
        await s.commit()


async def get_email(telegram_id: int) -> str | None:
    async with SessionLocal() as s:
        return await s.scalar(
            select(User.email).where(User.telegram_id == telegram_id)
        )


async def active_sub(telegram_id: int) -> Subscription | None:
    async with SessionLocal() as s:
        return await s.scalar(
            select(Subscription)
            .where(
                Subscription.telegram_id == telegram_id,
                Subscription.status == "active",
                Subscription.expires_at > _now(),
            )
            .order_by(Subscription.expires_at.desc())
            .limit(1)
        )


async def create_order(order_id: str, telegram_id: int) -> None:
    async with SessionLocal() as s:
        s.add(Order(id=order_id, telegram_id=telegram_id, status="pending"))
        await s.commit()


async def set_order_operation(order_id: str, operation_id: str) -> None:
    async with SessionLocal() as s:
        await s.execute(
            update(Order).where(Order.id == order_id).values(operation_id=operation_id)
        )
        await s.commit()


async def find_order(
    order_id: str | None = None, operation_id: str | None = None
) -> Order | None:
    async with SessionLocal() as s:
        if order_id:
            order = await s.get(Order, order_id)
            if order:
                return order
        if operation_id:
            return await s.scalar(
                select(Order).where(Order.operation_id == operation_id)
            )
        return None


async def pending_orders() -> list[Order]:
    async with SessionLocal() as s:
        rows = await s.scalars(
            select(Order).where(
                Order.status == "pending", Order.operation_id.is_not(None)
            )
        )
        return list(rows)


async def mark_order(order_id: str, status: str) -> None:
    async with SessionLocal() as s:
        await s.execute(
            update(Order).where(Order.id == order_id).values(status=status)
        )
        await s.commit()


async def record_payment(
    provider_payment_id: str,
    telegram_id: int,
    amount: str,
    status: str,
    raw_payload: dict,
    provider: str = "tochka",
) -> bool:
    """Idempotent insert. Returns True only on first insert — webhooks retry,
    so subscription extension must be gated on this."""
    async with SessionLocal() as s:
        stmt = (
            pg_insert(Payment)
            .values(
                provider=provider,
                provider_payment_id=provider_payment_id,
                telegram_id=telegram_id,
                amount=amount,
                status=status,
                raw_payload=raw_payload,
            )
            .on_conflict_do_nothing(index_elements=[Payment.provider_payment_id])
            .returning(Payment.id)
        )
        inserted = (await s.execute(stmt)).scalar()
        await s.commit()
        return inserted is not None


async def extend_subscription(
    telegram_id: int, days: int, payment_id: str
) -> Subscription:
    """Extend the active subscription or open a new one. Extension counts from
    the current expiry when still active (early renewal doesn't lose days)."""
    now = _now()
    async with SessionLocal() as s:
        current = await s.scalar(
            select(Subscription)
            .where(
                Subscription.telegram_id == telegram_id,
                Subscription.status == "active",
                Subscription.expires_at > now,
            )
            .order_by(Subscription.expires_at.desc())
            .limit(1)
        )
        if current:
            current.expires_at = current.expires_at + timedelta(days=days)
            current.payment_id = payment_id
            sub = current
        else:
            sub = Subscription(
                telegram_id=telegram_id,
                status="active",
                paid_at=now,
                expires_at=now + timedelta(days=days),
                payment_id=payment_id,
            )
            s.add(sub)
        await s.commit()
        return sub


async def expired_active_subs() -> list[Subscription]:
    async with SessionLocal() as s:
        rows = await s.scalars(
            select(Subscription).where(
                Subscription.status == "active",
                Subscription.expires_at <= _now(),
            )
        )
        return list(rows)


async def mark_sub(sub_id: int, status: str) -> None:
    async with SessionLocal() as s:
        await s.execute(
            update(Subscription).where(Subscription.id == sub_id).values(status=status)
        )
        await s.commit()
