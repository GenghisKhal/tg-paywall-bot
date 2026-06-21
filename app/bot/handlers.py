import logging

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    ChatJoinRequest,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from app import repo, tochka_client, yookassa_client
from app.config import settings

log = logging.getLogger(__name__)
router = Router()


class BuyFlow(StatesGroup):
    waiting_email = State()


def _buy_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💳 Оплатить подписку", callback_data="buy")]
        ]
    )


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    await repo.upsert_user(message.from_user.id, message.from_user.username)
    sub = await repo.active_sub(message.from_user.id)
    if sub:
        await message.answer(
            f"Подписка активна до <b>{sub.expires_at:%d.%m.%Y %H:%M} UTC</b>.\n"
            "Продлить можно в любой момент — дни суммируются.",
            reply_markup=_buy_kb(),
        )
    else:
        await message.answer(
            f"Доступ к закрытому каналу: <b>{settings.sub_price_rub} ₽ / "
            f"{settings.sub_days} дней</b>.",
            reply_markup=_buy_kb(),
        )


@router.message(Command("status"))
async def cmd_status(message: Message) -> None:
    sub = await repo.active_sub(message.from_user.id)
    if sub:
        await message.answer(
            f"Подписка активна до <b>{sub.expires_at:%d.%m.%Y %H:%M} UTC</b>."
        )
    else:
        await message.answer("Активной подписки нет.", reply_markup=_buy_kb())


@router.callback_query(F.data == "buy")
async def cb_buy(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    await repo.upsert_user(callback.from_user.id, callback.from_user.username)

    # both providers issue a 54-ФЗ receipt → need the buyer's email first
    if settings.receipt_enabled:
        email = await repo.get_email(callback.from_user.id)
        if not email:
            await state.set_state(BuyFlow.waiting_email)
            await callback.message.answer(
                "Для чека пришлите, пожалуйста, ваш email:"
            )
            return
    await _send_payment_link(callback.message, callback.from_user.id)


@router.message(BuyFlow.waiting_email)
async def on_email(message: Message, state: FSMContext) -> None:
    email = (message.text or "").strip()
    # light sanity check; YooKassa will reject a truly invalid email anyway
    if "@" not in email or "." not in email.rsplit("@", 1)[-1] or " " in email:
        await message.answer("Похоже на опечатку. Пришлите email ещё раз:")
        return
    await repo.set_email(message.from_user.id, email)
    await state.clear()
    await _send_payment_link(message, message.from_user.id)


async def _send_payment_link(message: Message, telegram_id: int) -> None:
    try:
        if settings.payment_provider == "tochka":
            email = (
                await repo.get_email(telegram_id) if settings.receipt_enabled else None
            )
            payment = await tochka_client.create_payment(telegram_id, email)
            url = payment["payment_link"]
        else:
            email = (
                await repo.get_email(telegram_id) if settings.receipt_enabled else None
            )
            payment = await yookassa_client.create_payment(telegram_id, email)
            url = payment["confirmation"]["confirmation_url"]
    except Exception:
        log.exception("failed to create payment for %s", telegram_id)
        await message.answer("Не удалось создать платёж, попробуйте позже.")
        return
    await message.answer(
        f"Сумма: <b>{settings.sub_price_rub} ₽</b>\n"
        "После оплаты бот пришлёт ссылку на канал.",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="Перейти к оплате", url=url)]]
        ),
    )


@router.chat_join_request(F.chat.id == settings.channel_id)
async def on_join_request(request: ChatJoinRequest) -> None:
    """The door check: nobody enters the channel without an active subscription,
    even with a forwarded invite link."""
    sub = await repo.active_sub(request.from_user.id)
    if sub:
        await request.approve()
        log.info("approved join for %s", request.from_user.id)
    else:
        await request.decline()
        try:
            await request.bot.send_message(
                request.from_user.id,
                "Заявка отклонена — нет активной подписки.",
                reply_markup=_buy_kb(),
            )
        except Exception:
            pass  # user never started the bot — Telegram forbids the DM
