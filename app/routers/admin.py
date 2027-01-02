import asyncio
import random
import time
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import admin_user
from ..bot.core import bot
from ..config import DEFAULT_SETTINGS, PLANS, settings
from ..db import get_session, get_settings
from ..models import (
    Attempt,
    Chapter,
    Olympiad,
    Order,
    Payment,
    Question,
    Setting,
    Subscription,
    User,
    Video,
    VideoView,
    utcnow,
)
from ..services import jobs, membership, notify, video_opt
from ..services.access import grant_subscription, month_key, require_subscriptions
from ..services.sales import decide_payment
from ..utils import esc, from_local, pretty_phone
from .olympiads import end_at, iso, ranking, status_of

router = APIRouter(prefix="/api/admin", dependencies=[Depends(admin_user)])

MAX_VIDEO = 1024 * 1024 * 1024  # 1 GB
MAX_IMAGE = 10 * 1024 * 1024


# ---------- Statistika ----------

@router.get("/stats")
async def stats(s: AsyncSession = Depends(get_session)):
    async def count(q):
        return (await s.execute(q)).scalar_one()

    day_ago = utcnow() - timedelta(days=1)
    orders = dict((await s.execute(select(Order.status, func.count()).group_by(Order.status))).all())
    by_region = (
        await s.execute(
            select(User.region, func.count()).where(User.region.isnot(None)).group_by(User.region).order_by(func.count().desc())
        )
    ).all()
    return {
        "users": await count(select(func.count()).select_from(User)),
        "registered": await count(select(func.count()).select_from(User).where(User.phone.isnot(None))),
        "new_today": await count(select(func.count()).select_from(User).where(User.created_at >= day_ago)),
        "orders": orders,
        "orders_today": await count(select(func.count()).select_from(Order).where(Order.created_at >= day_ago)),
        "payments_pending": await count(select(func.count()).select_from(Payment).where(Payment.status == "pending")),
        "subs_active": await count(
            select(func.count(func.distinct(Subscription.user_id))).where(Subscription.expires_at > utcnow())
        ),
        "attempts": await count(select(func.count()).select_from(Attempt).where(Attempt.finished_at.isnot(None))),
        "video_views_month": await count(select(func.count()).select_from(VideoView).where(VideoView.month == month_key())),
        # arxivdagi eski kitob testlari hisobga olinmaydi
        "videos": await count(
            select(func.count()).select_from(Question).join(Chapter, Chapter.id == Question.chapter_id)
            .where(Question.video_id.isnot(None), Chapter.active())
        ),
        "questions": await count(
            select(func.count()).select_from(Question).join(Chapter, Chapter.id == Question.chapter_id).where(Chapter.active())
        ),
        "regions": [{"region": r, "count": c} for r, c in by_region],
    }


# ---------- Buyurtmalar ----------

@router.get("/orders")
async def orders(status: str | None = None, s: AsyncSession = Depends(get_session)):
    q = select(Order).order_by(Order.id.desc()).limit(300)
    if status:
        q = q.where(Order.status == status)
    return [
        {
            "id": o.id,
            "name": f"{o.first_name} {o.last_name}",
            "phone": pretty_phone(o.phone),
            "region": o.region,
            "quantity": o.quantity,
            "comment": o.comment,
            "source": o.source,
            "status": o.status,
            "created_at": iso(o.created_at),
        }
        for o in (await s.execute(q)).scalars()
    ]


class StatusIn(BaseModel):
    status: str


@router.patch("/orders/{oid}")
async def order_status(oid: int, data: StatusIn, s: AsyncSession = Depends(get_session)):
    if data.status not in notify.ORDER_STATUS:
        raise HTTPException(422, "Holat noto'g'ri")
    o = await s.get(Order, oid)
    if not o:
        raise HTTPException(404)
    o.status = data.status
    await s.commit()
    return {"ok": True}


# ---------- To'lovlar va obunalar ----------

@router.get("/payments", dependencies=[Depends(require_subscriptions)])
async def payments(status: str | None = "pending", s: AsyncSession = Depends(get_session)):
    q = select(Payment, User).join(User, User.id == Payment.user_id).order_by(Payment.id.desc()).limit(200)
    if status:
        q = q.where(Payment.status == status)
    return [
        {
            "id": p.id,
            "user": u.full_name,
            "username": u.username,
            "phone": pretty_phone(u.phone or ""),
            "plan": p.plan,
            "amount": p.amount,
            "status": p.status,
            "has_receipt": bool(p.receipt_file_id),
            "created_at": iso(p.created_at),
        }
        for p, u in (await s.execute(q)).all()
    ]


@router.get("/payments/{pid}/receipt", dependencies=[Depends(require_subscriptions)])
async def receipt(pid: int, s: AsyncSession = Depends(get_session)):
    p = await s.get(Payment, pid)
    if not p or not p.receipt_file_id or not bot:
        raise HTTPException(404, "Chek yo'q")
    f = await bot.get_file(p.receipt_file_id)
    data = await bot.download_file(f.file_path)
    ext = (f.file_path or "").rsplit(".", 1)[-1].lower()
    media = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "pdf": "application/pdf"}.get(ext, "application/octet-stream")
    return Response(data.read(), media_type=media)


class DecideIn(BaseModel):
    approve: bool


@router.post("/payments/{pid}/decide", dependencies=[Depends(require_subscriptions)])
async def decide(pid: int, data: DecideIn, s: AsyncSession = Depends(get_session)):
    p = await s.get(Payment, pid)
    if not p:
        raise HTTPException(404)
    err = await decide_payment(s, p, data.approve)
    if err:
        raise HTTPException(409, err)
    return {"ok": True}


@router.get("/users")
async def users(q: str = "", s: AsyncSession = Depends(get_session)):
    query = select(User).order_by(User.id.desc()).limit(50)
    if q:
        like = f"%{q}%"
        conds = [User.first_name.ilike(like), User.last_name.ilike(like), User.phone.ilike(like), User.username.ilike(like)]
        if q.isdigit():
            conds.append(User.tg_id == int(q))
        query = query.where(or_(*conds))
    rows = (await s.execute(query)).scalars().all()
    subs = dict(
        (
            await s.execute(
                select(Subscription.user_id, func.max(Subscription.expires_at))
                .where(Subscription.user_id.in_([u.id for u in rows]))
                .group_by(Subscription.user_id)
            )
        ).all()
    )
    return [
        {
            "id": u.id,
            "tg_id": u.tg_id,
            "name": u.full_name,
            "username": u.username,
            "phone": pretty_phone(u.phone or ""),
            "region": u.region,
            "sub_until": iso(subs[u.id]) if subs.get(u.id) and subs[u.id] > utcnow() else None,
            "created_at": iso(u.created_at),
        }
        for u in rows
    ]


class GrantIn(BaseModel):
    user_id: int
    plan: str


@router.post("/subscriptions", dependencies=[Depends(require_subscriptions)])
async def grant(data: GrantIn, s: AsyncSession = Depends(get_session)):
    if data.plan not in PLANS or not await s.get(User, data.user_id):
        raise HTTPException(422, "Ma'lumot noto'g'ri")
    sub = await grant_subscription(s, data.user_id, data.plan)
    await s.commit()
    return {"expires_at": iso(sub.expires_at)}


# ---------- Savollar va videolar ----------

@router.get("/chapters")
async def chapters_list(s: AsyncSession = Depends(get_session)):
    vids = dict(
        (
            await s.execute(
                select(Question.chapter_id, func.count()).where(Question.video_id.isnot(None)).group_by(Question.chapter_id)
            )
        ).all()
    )
    rows = (await s.execute(select(Chapter).where(Chapter.active()).order_by(Chapter.num))).scalars().all()
    return [{"num": c.num, "title": c.title, "published": c.published, "videos": vids.get(c.id, 0)} for c in rows]


class PublishIn(BaseModel):
    published: bool


@router.patch("/chapters/{num}")
async def chapter_publish(num: int, data: PublishIn, s: AsyncSession = Depends(get_session)):
    c = (await s.execute(select(Chapter).where(Chapter.num == num, Chapter.active()))).scalar_one_or_none()
    if not c:
        raise HTTPException(404)
    c.published = data.published
    await s.commit()
    return {"num": c.num, "published": c.published}


@router.get("/chapters/{num}/questions")
async def chapter_questions(num: int, s: AsyncSession = Depends(get_session)):
    c = (await s.execute(select(Chapter).where(Chapter.num == num, Chapter.active()))).scalar_one_or_none()
    if not c:
        raise HTTPException(404)
    rows = (
        await s.execute(
            select(Question, Video).outerjoin(Video, Video.id == Question.video_id).where(Question.chapter_id == c.id).order_by(Question.num)
        )
    ).all()
    return {
        "chapter": {"num": c.num, "title": c.title, "published": c.published},
        "questions": [
            {
                "id": q.id,
                "num": q.num,
                "image": f"/media/{q.image}",
                "answer": q.answer,
                "video": {"id": v.id, "size": v.size, "title": v.title, "optimized": v.optimized} if v else None,
            }
            for q, v in rows
        ],
    }


class QuestionIn(BaseModel):
    answer: str = Field(pattern="^[abcd]$")


@router.patch("/questions/{qid}")
async def question_update(qid: int, data: QuestionIn, s: AsyncSession = Depends(get_session)):
    q = await s.get(Question, qid)
    if not q:
        raise HTTPException(404)
    q.answer = data.answer
    await s.commit()
    return {"ok": True}


async def _save_upload(f: UploadFile, rel: str, limit: int) -> int:
    path = settings.media_dir / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    size = 0
    tmp = path.with_suffix(path.suffix + ".part")
    with open(tmp, "wb") as out:
        while chunk := await f.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                out.close()
                tmp.unlink(missing_ok=True)
                raise HTTPException(413, "Fayl juda katta")
            out.write(chunk)
    tmp.replace(path)
    return size


@router.post("/questions/{qid}/image")
async def question_image(qid: int, file: UploadFile = File(...), s: AsyncSession = Depends(get_session)):
    q = await s.get(Question, qid)
    if not q:
        raise HTTPException(404)
    ext = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}.get(file.content_type or "")
    if not ext:
        raise HTTPException(415, "PNG, JPG yoki WEBP rasm yuklang")
    rel = f"questions/custom/q{q.id}_{int(time.time())}.{ext}"
    await _save_upload(file, rel, MAX_IMAGE)
    q.image = rel
    await s.commit()
    return {"image": f"/media/{rel}"}


@router.post("/questions/{qid}/video")
async def question_video(qid: int, file: UploadFile = File(...), s: AsyncSession = Depends(get_session)):
    q = await s.get(Question, qid)
    if not q:
        raise HTTPException(404)
    if not (file.content_type or "").startswith("video/"):
        raise HTTPException(415, "Video fayl yuklang (MP4)")
    c = await s.get(Chapter, q.chapter_id)
    rel = f"videos/ch{c.num:02d}_q{q.num:02d}_{int(time.time())}.mp4"
    size = await _save_upload(file, rel, MAX_VIDEO)
    old = q.video_id
    v = Video(path=rel, size=size, title=f"{c.num}-variant, {q.num}-savol yechimi")
    s.add(v)
    await s.flush()
    q.video_id = v.id
    await s.commit()
    if old:
        await _drop_video_if_unused(s, old)
    video_opt.enqueue(v.id)
    return {"video": {"id": v.id, "size": size, "optimized": False}}


@router.delete("/questions/{qid}/video")
async def question_video_delete(qid: int, s: AsyncSession = Depends(get_session)):
    q = await s.get(Question, qid)
    if not q or not q.video_id:
        raise HTTPException(404)
    old, q.video_id = q.video_id, None
    await s.commit()
    await _drop_video_if_unused(s, old)
    return {"ok": True}


async def _drop_video_if_unused(s: AsyncSession, vid: int) -> None:
    used = (await s.execute(select(func.count()).select_from(Question).where(Question.video_id == vid))).scalar_one()
    if used:
        return
    v = await s.get(Video, vid)
    if v:
        (settings.media_dir / v.path).unlink(missing_ok=True)
        # ko'rishlar tarixi saqlanadi (limit hisobi uchun), faqat fayl o'chiriladi


# ---------- Olimpiadalar ----------

class OlympiadIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    start_local: datetime  # Toshkent vaqti, masalan 2026-12-20T10:00
    duration_min: int = Field(ge=5, le=600)
    chapters: list[int] = []
    count: int = Field(default=20, ge=1, le=100)
    question_ids: list[int] = []
    announce: bool = True


@router.get("/olympiads")
async def olympiads(s: AsyncSession = Depends(get_session)):
    rows = (await s.execute(select(Olympiad).order_by(Olympiad.start_at.desc()))).scalars().all()
    counts = dict(
        (
            await s.execute(
                select(Attempt.olympiad_id, func.count()).where(Attempt.olympiad_id.isnot(None)).group_by(Attempt.olympiad_id)
            )
        ).all()
    )
    return [
        {
            "id": o.id,
            "title": o.title,
            "start_at": iso(o.start_at),
            "end_at": iso(end_at(o)),
            "duration_min": o.duration_min,
            "questions": len(o.question_ids),
            "participants": counts.get(o.id, 0),
            "status": status_of(o),
        }
        for o in rows
    ]


@router.post("/olympiads")
async def olympiad_create(data: OlympiadIn, s: AsyncSession = Depends(get_session)):
    start = from_local(data.start_local.replace(tzinfo=None))
    now = utcnow()
    if start < now - timedelta(minutes=10):
        raise HTTPException(422, "Boshlanish vaqti o'tib ketgan")
    start = max(start, now)  # joriy daqiqa tanlansa — darhol boshlanadi
    ids = data.question_ids
    if not ids:
        q = select(Question.id).join(Chapter, Chapter.id == Question.chapter_id).where(Chapter.active())
        if data.chapters:
            q = q.where(Chapter.num.in_(data.chapters))
        pool = list((await s.execute(q)).scalars())
        if not pool:
            raise HTTPException(422, "Savollar topilmadi")
        ids = random.sample(pool, min(data.count, len(pool)))
        # boblar tartibida: oson savollardan qiyiniga
        order = {qid: i for i, qid in enumerate(pool)}
        ids.sort(key=order.get)
    o = Olympiad(
        title=data.title.strip(),
        description=(data.description or "").strip() or None,
        start_at=start,
        duration_min=data.duration_min,
        question_ids=ids,
        announced=not data.announce,
    )
    s.add(o)
    await s.commit()
    if data.announce:
        asyncio.create_task(jobs.announce(o.id))
    return {"id": o.id, "questions": len(ids)}


@router.delete("/olympiads/{oid}")
async def olympiad_delete(oid: int, s: AsyncSession = Depends(get_session)):
    o = await s.get(Olympiad, oid)
    if not o:
        raise HTTPException(404)
    if status_of(o) != "upcoming":
        raise HTTPException(409, "Boshlangan olimpiadani o'chirib bo'lmaydi")
    await s.delete(o)
    await s.commit()
    return {"ok": True}


@router.get("/olympiads/{oid}/results")
async def olympiad_results(oid: int, s: AsyncSession = Depends(get_session)):
    o = await s.get(Olympiad, oid)
    if not o:
        raise HTTPException(404)
    rows = await ranking(s, o)
    phones = dict((await s.execute(select(User.id, User.phone).where(User.id.in_([r["user_id"] for r in rows])))).all())
    for r in rows:
        r["phone"] = pretty_phone(phones.get(r["user_id"]) or "")
    return rows


# ---------- Sozlamalar va xabar tarqatish ----------

@router.get("/follow-status")
async def follow_status(s: AsyncSession = Depends(get_session)):
    return await membership.diagnose(await get_settings(s))


@router.get("/settings")
async def get_cfg(s: AsyncSession = Depends(get_session)):
    return await get_settings(s)


@router.put("/settings")
async def put_cfg(data: dict[str, str], s: AsyncSession = Depends(get_session)):
    numeric = {"book_price", "free_videos_per_month", "price_1m", "price_3m", "price_12m"}
    for k, v in data.items():
        if k not in DEFAULT_SETTINGS:
            continue
        v = str(v).strip()
        if k in numeric and not v.replace(" ", "").isdigit():
            raise HTTPException(422, f"{k}: son kiriting")
        if k in numeric:
            v = v.replace(" ", "")
        if k == "require_follow" and v not in ("0", "1"):
            raise HTTPException(422, "require_follow: 0 yoki 1")
        row = await s.get(Setting, k)
        if row:
            row.value = v
        else:
            s.add(Setting(key=k, value=v))
    await s.commit()
    return await get_settings(s)


class BroadcastIn(BaseModel):
    text: str = Field(min_length=1, max_length=3500)


@router.post("/broadcast")
async def broadcast(data: BroadcastIn, s: AsyncSession = Depends(get_session)):
    ids = list((await s.execute(select(User.tg_id))).scalars())
    asyncio.create_task(notify.broadcast(ids, esc(data.text)))
    return {"queued": len(ids)}
