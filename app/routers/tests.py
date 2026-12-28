from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import is_admin, registered_user
from ..db import get_session
from ..models import Attempt, Chapter, Question, User, utcnow
from ..services.scoring import attempt_details, load_questions, score

router = APIRouter(prefix="/api")


TEST_MINUTES = 30
LIMIT = timedelta(minutes=TEST_MINUTES)
PASS_PERCENT = 70  # keyingi variant ochilishi uchun kerakli natija
GRACE = timedelta(seconds=10)  # oxirgi soniyada yuborilgan javob uchun tarmoq kechikishi


class AnswerIn(BaseModel):
    question_id: int
    answer: str = Field(pattern="^[abcd]$")


async def variant_locks(s: AsyncSession, user: User) -> dict[int, dict]:
    """Qulflangan variantlar: {num: {"num": avval ishlanadigan variant, "text": sabab}}.

    Ochiq variantlar ketma-ket yechiladi: oldingilarining har birida biror urinish kamida
    PASS_PERCENT bo'lishi kerak. Yopiq va savolsiz variantlar yo'lni to'smaydi. Adminga cheklov yo'q."""
    if is_admin(user):
        return {}
    rows = (
        await s.execute(
            select(Chapter.id, Chapter.num, func.count(Question.id))
            .join(Question, Question.chapter_id == Chapter.id)
            .where(Chapter.active(), Chapter.published.is_(True))
            .group_by(Chapter.id, Chapter.num)
            .order_by(Chapter.num)
        )
    ).all()
    tried, passed = set(), set()
    done = await s.execute(
        select(Attempt.chapter_id, Attempt.score, Attempt.total).where(
            Attempt.user_id == user.id, Attempt.chapter_id.isnot(None), Attempt.finished_at.isnot(None)
        )
    )
    for cid, sc, total in done.all():
        tried.add(cid)
        if total and sc * 100 >= total * PASS_PERCENT:
            passed.add(cid)
    locks: dict[int, dict] = {}
    first = None  # hali o'tilmagan birinchi variant
    for cid, num, count in rows:
        if first:
            locks[num] = first
        elif cid not in passed:
            need = -(-count * PASS_PERCENT // 100)
            again = "qayta ishlang" if cid in tried else "ishlang"
            first = {"num": num, "text": f"Avval {num}-variantni {again}: kamida {need} ta to'g'ri javob ({PASS_PERCENT}%) kerak"}
    return locks


@router.get("/chapters")
async def chapters(user: User = Depends(registered_user), s: AsyncSession = Depends(get_session)):
    q = select(Chapter).where(Chapter.active()).order_by(Chapter.num)
    if not is_admin(user):  # admin yopiq boblarni ham ko'radi (tekshirish uchun)
        q = q.where(Chapter.published.is_(True))
    rows = (await s.execute(q)).scalars().all()
    counts = dict(
        (await s.execute(select(Question.chapter_id, func.count()).group_by(Question.chapter_id))).all()
    )
    videos = dict(
        (
            await s.execute(
                select(Question.chapter_id, func.count()).where(Question.video_id.isnot(None)).group_by(Question.chapter_id)
            )
        ).all()
    )
    best = dict(
        (
            await s.execute(
                select(Attempt.chapter_id, func.max(Attempt.score))
                .where(Attempt.user_id == user.id, Attempt.chapter_id.isnot(None), Attempt.finished_at.isnot(None))
                .group_by(Attempt.chapter_id)
            )
        ).all()
    )
    locks = await variant_locks(s, user)
    return [
        {
            "num": c.num,
            "title": c.title,
            "page": c.page,
            "locked": locks.get(c.num),
            "questions": counts.get(c.id, 0),
            "videos": videos.get(c.id, 0),
            "best": best.get(c.id),
            "published": c.published,
        }
        for c in rows
    ]


async def _chapter(s: AsyncSession, num: int, user: User) -> Chapter:
    c = (await s.execute(select(Chapter).where(Chapter.num == num, Chapter.active()))).scalar_one_or_none()
    if not c or not (c.published or is_admin(user)):
        raise HTTPException(404, "Variant topilmadi")
    return c


# ---------- Test yechish ----------
# Urinish "Boshlash" bosilganda bazaga yoziladi: vaqt va javoblar serverda, ilovani yopib-ochish
# yoki sahifani yangilash vaqtni qayta boshlamaydi va javobni o'zgartirishga imkon bermaydi.

async def _finish(s: AsyncSession, a: Attempt) -> None:
    a.score = score(await load_questions(s, a.question_ids), a.answers)
    a.finished_at = min(utcnow(), a.started_at + LIMIT)
    await s.commit()


def _expired(a: Attempt) -> bool:
    return utcnow() >= a.started_at + LIMIT + GRACE


async def open_attempt(s: AsyncSession, user: User) -> Attempt | None:
    """Foydalanuvchining tugallanmagan bob testi. Vaqti o'tgan bo'lsa, yakunlab qo'yadi."""
    q = (
        select(Attempt)
        .where(Attempt.user_id == user.id, Attempt.chapter_id.isnot(None), Attempt.finished_at.is_(None))
        .order_by(Attempt.id)
    )
    for a in (await s.execute(q)).scalars().all():
        if not _expired(a):
            return a
        await _finish(s, a)
    return None


async def active_chapter(s: AsyncSession, user: User) -> int | None:
    a = await open_attempt(s, user)
    return (await s.get(Chapter, a.chapter_id)).num if a else None


async def finalize_expired_tests(s: AsyncSession) -> None:
    """Vaqti tugagan, lekin ilova yopilgani uchun yakunlanmagan testlar (fon vazifasi)."""
    q = select(Attempt).where(
        Attempt.chapter_id.isnot(None), Attempt.finished_at.is_(None), Attempt.started_at <= utcnow() - LIMIT - GRACE
    )
    for a in (await s.execute(q)).scalars().all():
        await _finish(s, a)


@router.get("/chapters/{num}/test")
async def chapter_test(num: int, user: User = Depends(registered_user), s: AsyncSession = Depends(get_session)):
    """Boshlash sahifasi uchun ma'lumot. Savollar faqat boshlangandan keyin beriladi."""
    active = await active_chapter(s, user)
    if active is not None:
        return {"active_chapter": active}
    c = await _chapter(s, num, user)
    count = (await s.execute(select(func.count()).where(Question.chapter_id == c.id))).scalar_one()
    return {
        "active_chapter": None,
        "chapter": {"num": c.num, "title": c.title, "page": c.page},
        "questions": count,
        "pass_percent": PASS_PERCENT,
        "locked": (await variant_locks(s, user)).get(num),
        "minutes": TEST_MINUTES,
    }


@router.post("/chapters/{num}/start")
async def chapter_start(num: int, user: User = Depends(registered_user), s: AsyncSession = Depends(get_session)):
    """Testni boshlaydi; boshlangan bo'lsa, o'sha urinishni davom ettiradi (vaqt to'xtamaydi)."""
    a = await open_attempt(s, user)
    if a:
        c = await s.get(Chapter, a.chapter_id)
        if c.num != num:
            raise HTTPException(409, f"Avval boshlangan {c.num}-variantni yakunlang")
    else:
        c = await _chapter(s, num, user)
        if lock := (await variant_locks(s, user)).get(num):
            raise HTTPException(403, lock["text"])
        ids = list(
            (await s.execute(select(Question.id).where(Question.chapter_id == c.id).order_by(Question.num))).scalars()
        )
        if not ids:
            raise HTTPException(409, "Bu variantda hali savollar yo'q")
        a = Attempt(user_id=user.id, chapter_id=c.id, question_ids=ids, answers={}, total=len(ids), started_at=utcnow())
        s.add(a)
        await s.commit()
    qs = await load_questions(s, a.question_ids)
    return {
        "attempt_id": a.id,
        "chapter": {"num": c.num, "title": c.title, "page": c.page},
        "end_at": (a.started_at + LIMIT).isoformat() + "Z",
        "server_now": utcnow().isoformat() + "Z",
        "questions": [{"id": q.id, "num": q.num, "image": f"/media/{q.image}"} for q in qs],
        "answers": a.answers,
    }


async def _my_test(s: AsyncSession, aid: int, user: User) -> Attempt:
    a = await s.get(Attempt, aid)
    if not a or a.user_id != user.id or not a.chapter_id:
        raise HTTPException(404, "Test topilmadi")
    return a


async def _state(s: AsyncSession, a: Attempt) -> dict:
    if a.finished_at:
        return {"finished": True, "result": await attempt_details(s, a)}
    return {"finished": False, "answers": a.answers}


@router.post("/attempts/{aid}/answer")
async def answer(
    aid: int, data: AnswerIn, user: User = Depends(registered_user), s: AsyncSession = Depends(get_session)
):
    """Javoblar faqat ketma-ket qabul qilinadi: savol tashlab ketilmaydi, berilgan javob o'zgarmaydi.
    Oxirgi savolga javob berilganda test o'zi yakunlanadi."""
    a = await _my_test(s, aid, user)
    if not a.finished_at and _expired(a):
        await _finish(s, a)
    # tugagan test yoki qayta yuborilgan javob (aloqa uzilgan bo'lsa): hozirgi holat qaytadi
    if a.finished_at or str(data.question_id) in a.answers:
        return await _state(s, a)
    if data.question_id != next(i for i in a.question_ids if str(i) not in a.answers):
        raise HTTPException(409, "Avval oldingi savolga javob bering")
    a.answers = {**a.answers, str(data.question_id): data.answer}
    if len(a.answers) == len(a.question_ids):
        await _finish(s, a)
    else:
        await s.commit()
    return await _state(s, a)


@router.post("/attempts/{aid}/timeout")
async def timeout(aid: int, user: User = Depends(registered_user), s: AsyncSession = Depends(get_session)):
    """Vaqt tugaganda: javob berilmagan savollar xato hisoblanadi. Muddatidan oldin yakunlab bo'lmaydi."""
    a = await _my_test(s, aid, user)
    if not a.finished_at:
        if utcnow() < a.started_at + LIMIT:
            raise HTTPException(409, "Vaqt hali tugamadi")
        await _finish(s, a)
    return await _state(s, a)


@router.get("/attempts")
async def my_attempts(user: User = Depends(registered_user), s: AsyncSession = Depends(get_session)):
    rows = (
        await s.execute(
            select(Attempt, Chapter.num, Chapter.title)
            .join(Chapter, Chapter.id == Attempt.chapter_id)
            .where(Attempt.user_id == user.id, Attempt.finished_at.isnot(None), Chapter.active())
            .order_by(Attempt.id.desc())
            .limit(50)
        )
    ).all()
    return [
        {
            "id": a.id,
            "chapter": num,
            "chapter_title": title,
            "score": a.score,
            "total": a.total,
            "finished_at": a.finished_at.isoformat() + "Z",
        }
        for a, num, title in rows
    ]


@router.get("/attempts/{aid}")
async def attempt(aid: int, user: User = Depends(registered_user), s: AsyncSession = Depends(get_session)):
    a = await s.get(Attempt, aid)
    if not a or a.user_id != user.id or not a.finished_at:
        raise HTTPException(404, "Natija topilmadi")
    if a.olympiad_id:
        from .olympiads import olympiad_finished

        if not await olympiad_finished(s, a.olympiad_id):
            raise HTTPException(403, "Natijalar olimpiada tugagach e'lon qilinadi")
    return await attempt_details(s, a)


# ---------- Umumiy reyting (bob testlari) ----------

async def test_ranking(s: AsyncSession, region: str | None = None) -> list[dict]:
    """Har bobning faqat BIRINCHI urinishi hisoblanadi (natija sahifasi javoblarni ko'rsatadi,
    qayta yechib reytingni ko'tarib bo'lmasin). Ko'p to'g'ri javob yuqorida; teng bo'lsa — kam vaqt."""
    first = (
        select(func.min(Attempt.id))
        .join(Chapter, Chapter.id == Attempt.chapter_id)
        .where(Attempt.finished_at.isnot(None), Chapter.active())
        .group_by(Attempt.user_id, Attempt.chapter_id)
    )
    q = select(Attempt, User).join(User, User.id == Attempt.user_id).where(Attempt.id.in_(first))
    if region:
        q = q.where(User.region == region)
    agg: dict[int, dict] = {}
    for a, u in (await s.execute(q)).all():
        if is_admin(u):
            continue
        r = agg.setdefault(
            u.id,
            {
                "user_id": u.id,
                "name": f"{u.first_name or ''} {(u.last_name or '')[:1]}.".strip(),
                "region": u.region,
                "score": 0,
                "total": 0,
                "chapters": 0,
                "duration_sec": 0,
            },
        )
        r["score"] += a.score
        r["total"] += a.total
        r["chapters"] += 1
        r["duration_sec"] += a.duration_sec
    rows = sorted(agg.values(), key=lambda r: (-r["score"], r["duration_sec"], r["user_id"]))
    prev, rank = None, 0
    for i, r in enumerate(rows, 1):
        key = (r["score"], r["duration_sec"])
        if key != prev:
            rank, prev = i, key
        r["rank"] = rank
    return rows


@router.get("/rating")
async def rating(region: str | None = None, user: User = Depends(registered_user), s: AsyncSession = Depends(get_session)):
    rows = await test_ranking(s, region or None)
    mine = next((r for r in rows if r["user_id"] == user.id), None)
    return {"total": len(rows), "top": rows[:100], "me": mine}
