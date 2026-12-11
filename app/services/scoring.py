from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Attempt, Chapter, Question


def score(questions: list[Question], answers: dict) -> int:
    return sum(1 for q in questions if (answers.get(str(q.id)) or "").lower() == q.answer)


def clean_answers(question_ids: list[int], answers: dict) -> dict:
    """Faqat shu testdagi savollar va a-d javoblar qoladi."""
    ids = {str(i) for i in question_ids}
    return {str(k): str(v).lower() for k, v in (answers or {}).items() if str(k) in ids and str(v).lower() in ("a", "b", "c", "d")}


async def load_questions(s: AsyncSession, ids: list[int]) -> list[Question]:
    rows = (await s.execute(select(Question).where(Question.id.in_(ids)))).scalars().all()
    by_id = {q.id: q for q in rows}
    return [by_id[i] for i in ids if i in by_id]


async def attempt_details(s: AsyncSession, a: Attempt, reveal: bool = True) -> dict:
    qs = await load_questions(s, a.question_ids)
    chapters = {c.id: c for c in (await s.execute(select(Chapter))).scalars().all()}
    items = []
    for i, q in enumerate(qs, 1):
        mine = a.answers.get(str(q.id))
        item = {
            "index": i,
            "question_id": q.id,
            "image": f"/media/{q.image}",
            "chapter": chapters[q.chapter_id].num,
            "num": q.num,
            "your": mine,
        }
        if reveal:
            item |= {"correct": q.answer, "ok": mine == q.answer, "video_id": q.video_id}
        items.append(item)
    return {
        "id": a.id,
        "chapter": chapters[a.chapter_id].num if a.chapter_id else None,
        "chapter_title": chapters[a.chapter_id].title if a.chapter_id else None,
        "olympiad_id": a.olympiad_id,
        "score": a.score if reveal else None,
        "total": a.total,
        "duration_sec": a.duration_sec,
        "finished_at": a.finished_at.isoformat() + "Z" if a.finished_at else None,
        "items": items,
    }
