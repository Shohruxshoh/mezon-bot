from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import is_admin, registered_user
from ..db import get_session
from ..models import Attempt, Olympiad, User, utcnow
from ..services.scoring import clean_answers, load_questions, score

router = APIRouter(prefix="/api/olympiads")

GRACE = timedelta(seconds=30)  # tarmoq kechikishi uchun


class AnswersIn(BaseModel):
    answers: dict[str, str]


def end_at(o: Olympiad):
    return o.start_at + timedelta(minutes=o.duration_min)


def status_of(o: Olympiad) -> str:
    now = utcnow()
    if now < o.start_at:
        return "upcoming"
    if now < end_at(o):
        return "active"
    return "finished"


async def olympiad_finished(s: AsyncSession, oid: int) -> bool:
    o = await s.get(Olympiad, oid)
    return bool(o) and status_of(o) == "finished"


async def my_attempt(s: AsyncSession, o: Olympiad, user: User) -> Attempt | None:
    q = select(Attempt).where(Attempt.olympiad_id == o.id, Attempt.user_id == user.id)
    return (await s.execute(q)).scalar_one_or_none()


def iso(dt):
    return dt.isoformat() + "Z" if dt else None


async def olympiad_out(s: AsyncSession, o: Olympiad, user: User) -> dict:
    a = await my_attempt(s, o, user)
    st = status_of(o)
    return {
        "id": o.id,
        "title": o.title,
        "description": o.description,
        "start_at": iso(o.start_at),
        "end_at": iso(end_at(o)),
        "duration_min": o.duration_min,
        "questions": len(o.question_ids),
        "status": st,
        "server_now": iso(utcnow()),
        "my": {
            "joined": bool(a),
            "submitted": bool(a and a.finished_at),
            "attempt_id": a.id if a else None,
            "score": a.score if a and st == "finished" else None,
        },
    }


async def _get(s: AsyncSession, oid: int) -> Olympiad:
    o = await s.get(Olympiad, oid)
    if not o:
        raise HTTPException(404, "Olimpiada topilmadi")
    return o


@router.get("")
async def olympiads(user: User = Depends(registered_user), s: AsyncSession = Depends(get_session)):
    rows = (await s.execute(select(Olympiad).order_by(Olympiad.start_at.desc()).limit(30))).scalars().all()
    return [await olympiad_out(s, o, user) for o in rows]


@router.get("/{oid}")
async def olympiad(oid: int, user: User = Depends(registered_user), s: AsyncSession = Depends(get_session)):
    o = await _get(s, oid)
    out = await olympiad_out(s, o, user)
    a = await my_attempt(s, o, user)
    if out["status"] == "active" and a and not a.finished_at:
        qs = await load_questions(s, o.question_ids)
        out["paper"] = {
            "questions": [{"id": q.id, "image": f"/media/{q.image}"} for q in qs],
            "answers": a.answers,
        }
    return out


@router.post("/{oid}/start")
async def start(oid: int, user: User = Depends(registered_user), s: AsyncSession = Depends(get_session)):
    o = await _get(s, oid)
    if status_of(o) != "active":
        raise HTTPException(409, "Olimpiada hozir faol emas")
    a = await my_attempt(s, o, user)
    if a and a.finished_at:
        raise HTTPException(409, "Siz bu olimpiadada qatnashib bo'lgansiz")
    if not a:
        a = Attempt(user_id=user.id, olympiad_id=o.id, question_ids=list(o.question_ids), total=len(o.question_ids))
        s.add(a)
        await s.commit()
    return await olympiad(oid, user, s)


async def _active_attempt(s: AsyncSession, o: Olympiad, user: User) -> Attempt:
    a = await my_attempt(s, o, user)
    if not a:
        raise HTTPException(409, "Avval olimpiadani boshlang")
    if a.finished_at:
        raise HTTPException(409, "Javoblar allaqachon topshirilgan")
    if utcnow() > end_at(o) + GRACE:
        raise HTTPException(409, "Olimpiada vaqti tugadi")
    return a


@router.post("/{oid}/save")
async def save(oid: int, data: AnswersIn, user: User = Depends(registered_user), s: AsyncSession = Depends(get_session)):
    o = await _get(s, oid)
    a = await _active_attempt(s, o, user)
    a.answers = clean_answers(a.question_ids, data.answers)
    await s.commit()
    return {"ok": True}


@router.post("/{oid}/submit")
async def submit(oid: int, data: AnswersIn, user: User = Depends(registered_user), s: AsyncSession = Depends(get_session)):
    o = await _get(s, oid)
    a = await _active_attempt(s, o, user)
    a.answers = clean_answers(a.question_ids, data.answers)
    a.score = score(await load_questions(s, a.question_ids), a.answers)
    a.finished_at = min(utcnow(), end_at(o))
    await s.commit()
    return {"ok": True, "end_at": iso(end_at(o))}


async def finalize_expired(s: AsyncSession, o: Olympiad) -> int:
    """Vaqt tugaganda topshirilmagan urinishlarni saqlangan javoblar bilan yakunlaydi."""
    rows = (
        await s.execute(select(Attempt).where(Attempt.olympiad_id == o.id, Attempt.finished_at.is_(None)))
    ).scalars().all()
    qs = await load_questions(s, o.question_ids)
    for a in rows:
        a.score = score(qs, a.answers)
        a.finished_at = end_at(o)
    await s.commit()
    return len(rows)


async def ranking(s: AsyncSession, o: Olympiad, region: str | None = None) -> list[dict]:
    q = (
        select(Attempt, User)
        .join(User, User.id == Attempt.user_id)
        .where(Attempt.olympiad_id == o.id, Attempt.finished_at.isnot(None))
    )
    if region:
        q = q.where(User.region == region)
    rows = (await s.execute(q)).all()
    rows.sort(key=lambda r: (-r[0].score, r[0].duration_sec, r[0].id))
    out, prev, rank = [], None, 0
    for i, (a, u) in enumerate(rows, 1):
        key = (a.score, a.duration_sec)
        if key != prev:
            rank, prev = i, key
        out.append(
            {
                "rank": rank,
                "user_id": u.id,
                "name": f"{u.first_name or ''} {(u.last_name or '')[:1]}.".strip(),
                "region": u.region,
                "score": a.score,
                "total": a.total,
                "duration_sec": a.duration_sec,
            }
        )
    return out


@router.get("/{oid}/leaderboard")
async def leaderboard(
    oid: int, region: str | None = None, user: User = Depends(registered_user), s: AsyncSession = Depends(get_session)
):
    o = await _get(s, oid)
    if status_of(o) != "finished" and not is_admin(user):
        raise HTTPException(403, "Reyting olimpiada tugagach e'lon qilinadi")
    await finalize_expired(s, o)
    rows = await ranking(s, o, region or None)
    mine = next((r for r in rows if r["user_id"] == user.id), None)
    return {"olympiad": await olympiad_out(s, o, user), "total": len(rows), "top": rows[:100], "me": mine}
