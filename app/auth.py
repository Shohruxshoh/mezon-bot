"""Telegram Web App initData tekshiruvi.

https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app
"""
import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .config import settings
from .db import get_session
from .models import User
from .services import membership

MAX_AGE = 7 * 24 * 3600


def validate_init_data(init_data: str, bot_token: str, max_age: int = MAX_AGE) -> dict:
    """Imzo to'g'ri bo'lsa Telegram foydalanuvchisini qaytaradi, aks holda ValueError."""
    pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    received = pairs.pop("hash", None)
    if not received:
        raise ValueError("hash yo'q")
    check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, received):
        raise ValueError("imzo noto'g'ri")
    if max_age and time.time() - int(pairs.get("auth_date", 0)) > max_age:
        raise ValueError("eskirgan")
    user = json.loads(pairs.get("user", "{}"))
    if "id" not in user:
        raise ValueError("user yo'q")
    return user


async def current_user(
    x_init_data: str | None = Header(default=None),
    x_dev_user: str | None = Header(default=None),
    s: AsyncSession = Depends(get_session),
) -> User:
    if x_init_data:
        try:
            tg = validate_init_data(x_init_data, settings.bot_token)
        except ValueError as e:
            raise HTTPException(401, f"Telegram ma'lumoti yaroqsiz: {e}")
    elif settings.dev_mode and not settings.bot_token and x_dev_user and x_dev_user.isdigit():
        # faqat lokal sinov: bot tokeni bo'lmasa ishlaydi, serverda hech qachon
        tg = {"id": int(x_dev_user), "first_name": "Sinov", "username": "dev"}
    else:
        raise HTTPException(401, "Ilovani Telegram ichida oching")

    user = (await s.execute(select(User).where(User.tg_id == tg["id"]))).scalar_one_or_none()
    name = " ".join(x for x in (tg.get("first_name"), tg.get("last_name")) if x)
    if user is None:
        user = User(tg_id=tg["id"], username=tg.get("username"), tg_name=name)
        s.add(user)
        await s.commit()
    elif user.username != tg.get("username") or user.tg_name != name:
        user.username, user.tg_name = tg.get("username"), name
        await s.commit()
    return user


def is_admin(user: User) -> bool:
    return user.tg_id in settings.admin_ids


FOLLOW_REQUIRED = "Avval MEZON Telegram kanali va Instagram sahifasiga obuna bo'ling"  # ilova "kanal" so'zini qidiradi


async def follower_user(user: User = Depends(current_user), s: AsyncSession = Depends(get_session)) -> User:
    """Majburiy obuna (admin sozlamasida yoqilgan bo'lsa)."""
    if not (await membership.status(s, user))["ok"]:
        raise HTTPException(403, FOLLOW_REQUIRED)
    return user


async def registered_user(user: User = Depends(follower_user)) -> User:
    if not user.registered:
        raise HTTPException(403, "Avval ro'yxatdan o'ting")
    return user


async def admin_user(user: User = Depends(current_user)) -> User:
    if not is_admin(user):
        raise HTTPException(403, "Faqat admin uchun")
    return user
