"""Obuna, oylik bepul video limiti va video havolalarini imzolash."""
import base64
import hashlib
import hmac
import time
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import is_admin
from ..config import PLANS, settings
from ..db import get_settings
from ..models import Subscription, User, VideoView, utcnow

TOKEN_TTL = 15 * 60


def local_now() -> datetime:
    return utcnow() + timedelta(hours=settings.tz_offset_hours)


def month_key() -> str:
    return local_now().strftime("%Y-%m")


def add_months(dt: datetime, months: int) -> datetime:
    m = dt.month - 1 + months
    y, m = dt.year + m // 12, m % 12 + 1
    days = [31, 29 if y % 4 == 0 and (y % 100 or y % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    return dt.replace(year=y, month=m, day=min(dt.day, days[m - 1]))


async def active_subscription(s: AsyncSession, user: User) -> Subscription | None:
    q = (
        select(Subscription)
        .where(Subscription.user_id == user.id, Subscription.expires_at > utcnow())
        .order_by(Subscription.expires_at.desc())
        .limit(1)
    )
    return (await s.execute(q)).scalar_one_or_none()


async def grant_subscription(s: AsyncSession, user_id: int, plan: str, payment_id: int | None = None) -> Subscription:
    """Obunani faollashtiradi; amaldagi obuna bo'lsa, uning oxiridan davom ettiradi."""
    last = (
        await s.execute(
            select(func.max(Subscription.expires_at)).where(Subscription.user_id == user_id)
        )
    ).scalar()
    start = max(last, utcnow()) if last else utcnow()
    sub = Subscription(
        user_id=user_id, plan=plan, starts_at=start, expires_at=add_months(start, PLANS[plan]), payment_id=payment_id
    )
    s.add(sub)
    return sub


async def free_limit(s: AsyncSession) -> int:
    return int((await get_settings(s))["free_videos_per_month"])


async def free_used(s: AsyncSession, user: User) -> int:
    q = select(func.count()).select_from(VideoView).where(
        VideoView.user_id == user.id, VideoView.month == month_key(), VideoView.free.is_(True)
    )
    return (await s.execute(q)).scalar_one()


def require_subscriptions() -> None:
    """Obuna o'chiq bo'lsa, to'lov va obuna API'lari yo'qdek javob beradi."""
    if not settings.subscriptions:
        from fastapi import HTTPException

        raise HTTPException(404, "Obuna hozircha mavjud emas")


async def video_status(s: AsyncSession, user: User) -> dict:
    if not settings.subscriptions:
        return {"paid": False, "subscribed": False, "expires_at": None, "free_limit": 0, "free_left": 0}
    sub = await active_subscription(s, user)
    limit = await free_limit(s)
    used = await free_used(s, user)
    return {
        "paid": True,
        "subscribed": bool(sub) or is_admin(user),
        "expires_at": sub.expires_at.isoformat() + "Z" if sub else None,
        "free_limit": limit,
        "free_left": max(0, limit - used),
    }


async def try_watch(s: AsyncSession, user: User, video_id: int) -> tuple[bool, dict]:
    """Videoni ko'rishga ruxsat bormi. Ruxsat bo'lsa, ko'rishni yozib qo'yadi."""
    month = month_key()
    seen = (
        await s.execute(
            select(VideoView).where(
                VideoView.user_id == user.id, VideoView.video_id == video_id, VideoView.month == month
            )
        )
    ).scalar_one_or_none()
    status = await video_status(s, user)
    if seen:
        return True, status
    if not status["paid"] or status["subscribed"]:
        s.add(VideoView(user_id=user.id, video_id=video_id, month=month, free=False))
        await s.commit()
        return True, status
    if status["free_left"] > 0:
        s.add(VideoView(user_id=user.id, video_id=video_id, month=month, free=True))
        await s.commit()
        status["free_left"] -= 1
        return True, status
    return False, status


def _sig(payload: str) -> str:
    mac = hmac.new(settings.secret_key.encode(), payload.encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(mac[:18]).decode()


def sign_video(video_id: int, user_id: int, ttl: int = TOKEN_TTL) -> str:
    payload = f"{video_id}.{user_id}.{int(time.time()) + ttl}"
    return f"{payload}.{_sig(payload)}"


def verify_video_token(token: str) -> int | None:
    try:
        vid, uid, exp, sig = token.split(".")
    except ValueError:
        return None
    payload = f"{vid}.{uid}.{exp}"
    if not hmac.compare_digest(_sig(payload), sig) or int(exp) < time.time():
        return None
    return int(vid)
