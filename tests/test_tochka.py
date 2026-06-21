from unittest.mock import AsyncMock, patch

import jwt as pyjwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app import repo, service, tochka_client
from app.db import engine, init_db
from app.models import Base

TG_ID = 777000222


@pytest.fixture(autouse=True)
async def clean_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await init_db()
    yield
    await engine.dispose()


@pytest.fixture
def bank_keypair():
    """Pretend to be the bank: sign webhooks with our own RSA key and plant
    the public half into the client's key cache."""
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    old = tochka_client._public_key
    tochka_client._public_key = private.public_key()
    yield private
    tochka_client._public_key = old


def sign(private, claims: dict) -> str:
    return pyjwt.encode(claims, private, algorithm="RS256")


async def test_webhook_signature_verified(bank_keypair):
    claims = {"webhookType": "acquiringInternetPayment", "status": "APPROVED"}
    token = sign(bank_keypair, claims)
    assert await tochka_client.verify_webhook(token) == claims


async def test_webhook_bad_signature_rejected(bank_keypair):
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    token = sign(other, {"webhookType": "acquiringInternetPayment"})
    with pytest.raises(pyjwt.InvalidTokenError):
        await tochka_client.verify_webhook(token)


async def test_order_maps_payment_to_user_and_grants_access():
    await repo.upsert_user(TG_ID, "tester")
    await repo.create_order("order-uuid-1", TG_ID)
    await repo.set_order_operation("order-uuid-1", "op-1")

    claims = {
        "webhookType": "acquiringInternetPayment",
        "status": "APPROVED",
        "operationId": "op-1",
        "paymentLinkId": "order-uuid-1",
        "amount": 499.0,
    }
    with (
        patch("app.service.bot") as bot,
    ):
        bot.create_chat_invite_link = AsyncMock(
            return_value=type("L", (), {"invite_link": "https://t.me/+test"})()
        )
        bot.send_message = AsyncMock()
        await service.process_tochka_webhook(claims)
        # replay must be a no-op
        await service.process_tochka_webhook(claims)

        assert bot.send_message.await_count == 1

    sub = await repo.active_sub(TG_ID)
    assert sub is not None and sub.payment_id == "op-1"
    order = await repo.find_order(order_id="order-uuid-1")
    assert order.status == "paid"


async def test_create_payment_with_receipt_builds_fiscal_body(monkeypatch):
    captured = {}

    class FakeResp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"Data": {"operationId": "op-r", "paymentLink": "https://pay/x"}}

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, json=None, headers=None):
            captured["url"] = url
            captured["json"] = json
            return FakeResp()

    monkeypatch.setattr(tochka_client.httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(tochka_client.settings, "receipt_enabled", True)
    monkeypatch.setattr(tochka_client.settings, "tochka_tax_system_code", "usn_income")
    monkeypatch.setattr(tochka_client.settings, "tochka_vat_type", "none")

    res = await tochka_client.create_payment(TG_ID, email="buyer@example.com")

    assert res["operation_id"] == "op-r"
    assert captured["url"].endswith("/payments_with_receipt")
    data = captured["json"]["Data"]
    assert data["taxSystemCode"] == "usn_income"
    assert data["Client"]["email"] == "buyer@example.com"
    item = data["Items"][0]
    assert item["vatType"] == "none"
    assert item["paymentObject"] == "service"
    assert item["paymentMethod"] == "full_payment"
    # total equals item price * quantity
    assert data["amount"] == item["amount"] * item["quantity"]
    # order row recorded with the returned operation id
    assert (await repo.find_order(operation_id="op-r")) is not None


async def test_create_payment_with_receipt_requires_email(monkeypatch):
    monkeypatch.setattr(tochka_client.settings, "receipt_enabled", True)
    with pytest.raises(ValueError):
        await tochka_client.create_payment(TG_ID, email=None)


async def test_webhook_ignores_unknown_order():
    claims = {
        "webhookType": "acquiringInternetPayment",
        "status": "APPROVED",
        "operationId": "op-ghost",
        "paymentLinkId": "no-such-order",
        "amount": 499.0,
    }
    with patch("app.service.bot") as bot:
        bot.send_message = AsyncMock()
        await service.process_tochka_webhook(claims)  # must not raise
        bot.send_message.assert_not_awaited()
