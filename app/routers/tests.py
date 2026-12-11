from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import is_admin, registered_user
from ..db import get_session
from ..models import Attempt, Chapter, Question, User, utcnow
from ..services.scoring import attempt_details, clean_answers, load_questions, score

router = APIRouter(prefix="/api")


class SubmitIn(BaseModel):
    answers: dict[str, str]
    duration_sec: int | None = None


@router.get("/chapters")
async def chapters(user: User = Depends(registered_user), s: AsyncSession = Depends(get_session)):
    q = select(Chapter).order_by(Chapter.num)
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
    return [
        {
            "num": c.num,
            "title": c.title,
            "page": c.page,
            "questions": counts.get(c.id, 0),
            "videos": videos.get(c.id, 0),
            "best": best.get(c.id),
            "published": c.published,
        }
        for c in rows
    ]


async def _chapter(s: AsyncSession, num: int, user: User) -> Chapter:
    c = (await s.execute(select(Chapter).where(Chapter.num == num))).scalar_one_or_none()
    if not c or not (c.published or is_admin(user)):
        raise HTTPException(404, "Bob topilmadi")
    return c


@router.get("/chapters/{num}/test")
async def chapter_test(num: int, user: User = Depends(registered_user), s: AsyncSession = Depends(get_session)):
    c = await _chapter(s, num, user)
    qs = (await s.execute(select(Question).where(Question.chapter_id == c.id).order_by(Question.num))).scalars().all()
    return {
        "chapter": {"num": c.num, "title": c.title, "page": c.page},
        "questions": [{"id": q.id, "num": q.num, "image": f"/media/{q.image}"} for q in qs],
    }


@router.post("/chapters/{num}/submit")
async def chapter_submit(
    num: int, data: SubmitIn, user: User = Depends(registered_user), s: AsyncSession = Depends(get_session)
):
    c = await _chapter(s, num, user)
    ids = list(
        (await s.execute(select(Question.id).where(Question.chapter_id == c.id).order_by(Question.num))).scalars()
    )
    answers = clean_answers(ids, data.answers)
    qs = await load_questions(s, ids)
    now = utcnow()
    dur = max(0, min(int(data.duration_sec or 0), 6 * 3600))
    a = Attempt(
        user_id=user.id,
        chapter_id=c.id,
        question_ids=ids,
        answers=answers,
        score=score(qs, answers),
        total=len(ids),
        started_at=now - timedelta(seconds=dur),
        finished_at=now,
    )
    s.add(a)
    await s.commit()
    return await attempt_details(s, a)


@router.get("/attempts")
async def my_attempts(user: User = Depends(registered_user), s: AsyncSession = Depends(get_session)):
    rows = (
        await s.execute(
            select(Attempt, Chapter.num, Chapter.title)
            .join(Chapter, Chapter.id == Attempt.chapter_id)
            .where(Attempt.user_id == user.id, Attempt.finished_at.isnot(None))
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
