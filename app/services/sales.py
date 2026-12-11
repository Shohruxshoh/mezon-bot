"""Buyurtma va obuna to'lovlari: bot ham, Web App ham shu funksiyalardan foydalanadi."""
from sqlalchemy.ext.asyncio import AsyncSession

from ..bot.core import webapp_url
from ..config import PLAN_NAMES
from ..db import get_settings
from ..models import Order, Payment, User, utcnow
from ..utils import fmt_local
from . import notify
from .access import grant_subscription


async def create_order(s: AsyncSession, user: User | None, data: dict, source: str) -> Order:
    o = Order(
        user_id=user.id if user else None,
        first_name=data["first_name"],
        last_name=data["last_name"],
        phone=data["phone"],
        region=data["region"],
        quantity=max(1, min(int(data.get("quantity") or 1), 100)),
        comment=(data.get("comment") or "").strip()[:500] or None,
        source=source,
    )
    s.add(o)
    await s.commit()
    await notify.to_admins(notify.order_text(o), notify.order_kb(o))
    return o


async def attach_receipt(s: AsyncSession, p: Payment, user: User, file_id: str, is_photo: bool) -> None:
    p.receipt_file_id = file_id
    p.status = "pending"
    await s.commit()
    kw = {"photo": file_id} if is_photo else {"document": file_id}
    await notify.to_admins(notify.payment_text(p, user), notify.payment_kb(p), **kw)


async def decide_payment(s: AsyncSession, p: Payment, approve: bool) -> str | None:
    """To'lovni tasdiqlaydi yoki rad etadi. Xato bo'lsa sababini qaytaradi."""
    if p.status not in ("pending", "new"):
        return "Bu to'lov allaqachon ko'rib chiqilgan"
    p.status = "approved" if approve else "rejected"
    p.decided_at = utcnow()
    user = await s.get(User, p.user_id)
    if approve:
        sub = await grant_subscription(s, p.user_id, p.plan, p.id)
        await s.commit()
        await notify.to_user(
            user.tg_id,
            f"✅ To'lovingiz tasdiqlandi!\n\n<b>{PLAN_NAMES[p.plan]}</b> obuna faol: "
            f"{fmt_local(sub.expires_at)} gacha.\nEndi barcha video yechimlarni cheklovsiz ko'rishingiz mumkin.",
            webapp_button("🎬 Videolarni ko'rish", "tests"),
        )
    else:
        await s.commit()
        contact = (await get_settings(s))["contact_telegram"]
        await notify.to_user(
            user.tg_id,
            "❌ To'lov tasdiqlanmadi. Chek noto'g'ri yoki summa mos emas bo'lishi mumkin.\n"
            f"Savol bo'lsa, {contact} ga yozing.",
        )
    return None


def webapp_button(text: str, route: str = ""):
    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=text, web_app=WebAppInfo(url=webapp_url(route)))]]
    )
