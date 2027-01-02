from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import current_user, follower_user, is_admin
from ..bot.core import info as bot_info
from ..config import PLAN_NAMES, PLANS, REGIONS, settings
from ..db import get_session, get_settings
from ..models import User
from ..services import membership
from ..services.access import video_status
from ..utils import clean_name, normalize_phone
from .tests import active_chapter

router = APIRouter(prefix="/api")


class RegisterIn(BaseModel):
    first_name: str = Field(min_length=2, max_length=64)
    last_name: str = Field(min_length=2, max_length=64)
    phone: str
    region: str


def user_out(u: User) -> dict:
    return {
        "id": u.id,
        "tg_id": u.tg_id,
        "first_name": u.first_name,
        "last_name": u.last_name,
        "phone": u.phone,
        "region": u.region,
        "registered": u.registered,
        "is_admin": is_admin(u),
    }


@router.get("/me")
async def me(user: User = Depends(current_user), s: AsyncSession = Depends(get_session)):
    cfg = await get_settings(s)
    return {
        "user": user_out(user),
        "follow": {**membership.links(cfg), **await membership.check(user, cfg, fresh=True)},
        "video": await video_status(s, user),
        "active_test": await active_chapter(s, user),  # boshlangan test: ilova to'g'ri o'sha yerda ochiladi
        "config": {
            "regions": REGIONS,
            "bot_username": bot_info["username"],
            "book_price": int(cfg["book_price"]),
            "contact_phone": cfg["contact_phone"],
            "contact_telegram": cfg["contact_telegram"],
            "instagram": cfg["instagram"],
            "subscriptions": settings.subscriptions,
            "plans": [
                {"id": k, "name": PLAN_NAMES[k], "months": m, "price": int(cfg[f"price_{k}"])}
                for k, m in PLANS.items()
            ]
            if settings.subscriptions
            else [],
        },
    }


@router.post("/me/follow-check")
async def follow_check(user: User = Depends(current_user), s: AsyncSession = Depends(get_session)):
    """"Tekshirish" tugmasi: keshsiz, Telegram'dan qaytadan so'raydi."""
    return await membership.status(s, user, fresh=True)


@router.post("/me/instagram")
async def instagram_opened(user: User = Depends(current_user), s: AsyncSession = Depends(get_session)):
    """Obuna sahifasidagi Instagram tugmasi bosildi."""
    user.ig_opened = True
    await s.commit()
    return {"ok": True}


@router.post("/me/register")
async def register(data: RegisterIn, user: User = Depends(follower_user), s: AsyncSession = Depends(get_session)):
    phone = normalize_phone(data.phone)
    if not phone:
        raise HTTPException(422, "Telefon raqam noto'g'ri. Masalan: +998 90 123 45 67")
    if data.region not in REGIONS:
        raise HTTPException(422, "Viloyatni tanlang")
    user.first_name = clean_name(data.first_name)
    user.last_name = clean_name(data.last_name)
    user.phone = phone
    user.region = data.region
    await s.commit()
    return {"user": user_out(user)}
