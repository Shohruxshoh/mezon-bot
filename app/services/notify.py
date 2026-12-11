"""Bot orqali admin guruhga va foydalanuvchilarga xabarlar."""
import asyncio
import logging

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from ..bot.core import bot
from ..config import PLAN_NAMES, settings
from ..models import Order, Payment, User
from ..utils import esc, money, pretty_phone

log = logging.getLogger(__name__)

ORDER_STATUS = {"new": "🆕 Yangi", "contacted": "📞 Bog'lanildi", "delivered": "✅ Yetkazildi", "cancelled": "❌ Bekor qilindi"}
PAY_STATUS = {"new": "⏳ Chek kutilmoqda", "pending": "🧾 Tekshirilmoqda", "approved": "✅ Tasdiqlandi", "rejected": "❌ Rad etildi", "cancelled": "↩️ Bekor qilindi"}


def admin_targets() -> list[int]:
    return [settings.admin_chat_id] if settings.admin_chat_id else list(settings.admin_ids)


def order_text(o: Order) -> str:
    lines = [
        f"<b>📚 Kitob buyurtmasi #{o.id}</b>",
        f"👤 {esc(o.first_name)} {esc(o.last_name)}",
        f"📞 {esc(pretty_phone(o.phone))}",
        f"📍 {esc(o.region)}",
        f"🔢 Soni: {o.quantity} ta",
        f"🔗 Manba: {'Web App' if o.source == 'webapp' else 'Bot'}",
    ]
    if o.comment:
        lines.append(f"💬 {esc(o.comment)}")
    lines.append(f"\nHolati: <b>{ORDER_STATUS.get(o.status, o.status)}</b>")
    return "\n".join(lines)


def order_kb(o: Order) -> InlineKeyboardMarkup:
    btns = [
        InlineKeyboardButton(text=ORDER_STATUS[k], callback_data=f"ord:{k}:{o.id}")
        for k in ("contacted", "delivered", "cancelled")
        if k != o.status
    ]
    return InlineKeyboardMarkup(inline_keyboard=[btns[:2], btns[2:]] if len(btns) > 2 else [btns])


def payment_text(p: Payment, u: User) -> str:
    who = f"@{esc(u.username)}" if u.username else f"id {u.tg_id}"
    return (
        f"<b>🧾 Obuna to'lovi #{p.id}</b>\n"
        f"👤 {esc(u.full_name)} ({who})\n"
        f"📞 {esc(pretty_phone(u.phone or ''))}\n"
        f"📦 Reja: {PLAN_NAMES.get(p.plan, p.plan)}\n"
        f"💰 Summa: {money(p.amount)}\n\n"
        f"Holati: <b>{PAY_STATUS.get(p.status, p.status)}</b>"
    )


def payment_kb(p: Payment) -> InlineKeyboardMarkup | None:
    if p.status != "pending":
        return None
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Tasdiqlash", callback_data=f"pay:ok:{p.id}"),
                InlineKeyboardButton(text="❌ Rad etish", callback_data=f"pay:no:{p.id}"),
            ]
        ]
    )


async def to_admins(text: str, reply_markup=None, photo: str | None = None, document: str | None = None) -> None:
    if not bot:
        log.info("BOT yo'q, admin xabari: %s", text)
        return
    for chat in admin_targets():
        try:
            if photo:
                await bot.send_photo(chat, photo, caption=text, reply_markup=reply_markup)
            elif document:
                await bot.send_document(chat, document, caption=text, reply_markup=reply_markup)
            else:
                await bot.send_message(chat, text, reply_markup=reply_markup)
        except Exception as e:  # admin guruhi topilmasa ham ilova ishlashda davom etadi
            log.warning("Admin %s ga yuborilmadi: %s", chat, e)


async def to_user(tg_id: int, text: str, reply_markup=None) -> bool:
    if not bot:
        log.info("BOT yo'q, %s ga: %s", tg_id, text)
        return False
    try:
        await bot.send_message(tg_id, text, reply_markup=reply_markup)
        return True
    except Exception as e:
        log.info("%s ga yuborilmadi: %s", tg_id, e)
        return False


async def broadcast(tg_ids: list[int], text: str, reply_markup=None, per_second: int = 20) -> int:
    """Ko'p foydalanuvchiga sekin yuborish (Telegram limiti ~30 xabar/s)."""
    sent = 0
    for i, tg_id in enumerate(tg_ids):
        if await to_user(tg_id, text, reply_markup):
            sent += 1
        if (i + 1) % per_second == 0:
            await asyncio.sleep(1.05)
    log.info("Tarqatildi: %s/%s", sent, len(tg_ids))
    return sent
