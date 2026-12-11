from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import current_user, follower_user, registered_user
from ..bot.core import info as bot_info
from ..config import PLAN_NAMES, PLANS, REGIONS
from ..db import get_session, get_settings
from ..models import Order, Payment, User
from ..services.access import require_subscriptions
from ..services.sales import create_order
from ..utils import clean_name, normalize_phone

router = APIRouter(prefix="/api")


class OrderIn(BaseModel):
    first_name: str = Field(min_length=2, max_length=64)
    last_name: str = Field(min_length=2, max_length=64)
    phone: str
    region: str
    quantity: int = Field(default=1, ge=1, le=100)
    comment: str | None = Field(default=None, max_length=500)


@router.post("/orders")
async def order(data: OrderIn, user: User = Depends(follower_user), s: AsyncSession = Depends(get_session)):
    phone = normalize_phone(data.phone)
    if not phone:
        raise HTTPException(422, "Telefon raqam noto'g'ri. Masalan: +998 90 123 45 67")
    if data.region not in REGIONS:
        raise HTTPException(422, "Viloyatni tanlang")
    d = data.model_dump() | {
        "phone": phone,
        "first_name": clean_name(data.first_name),
        "last_name": clean_name(data.last_name),
    }
    if not user.registered:
        user.first_name, user.last_name, user.phone, user.region = d["first_name"], d["last_name"], phone, d["region"]
    o = await create_order(s, user, d, "webapp")
    return {"id": o.id, "quantity": o.quantity}


@router.get("/orders")
async def my_orders(user: User = Depends(current_user), s: AsyncSession = Depends(get_session)):
    rows = (await s.execute(select(Order).where(Order.user_id == user.id).order_by(Order.id.desc()))).scalars().all()
    return [
        {"id": o.id, "quantity": o.quantity, "status": o.status, "created_at": o.created_at.isoformat() + "Z"}
        for o in rows
    ]


class PaymentIn(BaseModel):
    plan: str


@router.post("/payments", dependencies=[Depends(require_subscriptions)])
async def new_payment(data: PaymentIn, user: User = Depends(registered_user), s: AsyncSession = Depends(get_session)):
    if data.plan not in PLANS:
        raise HTTPException(422, "Reja noto'g'ri")
    cfg = await get_settings(s)
    # chek yuborilmagan eski so'rovlar bekor bo'ladi: chek har doim oxirgi so'rovga biriktiriladi
    for old in (
        await s.execute(select(Payment).where(Payment.user_id == user.id, Payment.status == "new"))
    ).scalars():
        old.status = "cancelled"
    p = Payment(user_id=user.id, plan=data.plan, amount=int(cfg[f"price_{data.plan}"]))
    s.add(p)
    await s.commit()
    return payment_out(p, cfg)


def payment_out(p: Payment, cfg: dict) -> dict:
    bot = bot_info["username"]
    return {
        "id": p.id,
        "plan": p.plan,
        "plan_name": PLAN_NAMES[p.plan],
        "amount": p.amount,
        "status": p.status,
        "card_number": cfg["card_number"],
        "card_holder": cfg["card_holder"],
        "bot_link": f"https://t.me/{bot}?start=pay_{p.id}" if bot else None,
        "created_at": p.created_at.isoformat() + "Z",
    }


@router.get("/payments", dependencies=[Depends(require_subscriptions)])
async def my_payments(user: User = Depends(current_user), s: AsyncSession = Depends(get_session)):
    cfg = await get_settings(s)
    rows = (
        await s.execute(select(Payment).where(Payment.user_id == user.id).order_by(Payment.id.desc()).limit(20))
    ).scalars().all()
    return [payment_out(p, cfg) for p in rows]
