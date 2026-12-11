import json
from collections.abc import AsyncIterator

from sqlalchemy import inspect, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from .config import DEFAULT_SETTINGS, ROOT, settings
from .models import Base, Chapter, Question, Setting

engine = create_async_engine(settings.database_url)
Session = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with Session() as s:
        yield s


async def init_db() -> None:
    if settings.database_url.startswith("sqlite"):
        (ROOT / "data").mkdir(exist_ok=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_add_missing_columns)
    async with Session() as s:
        await seed(s)


# Eski bazaga keyin qo'shilgan ustunlar (create_all mavjud jadvalni o'zgartirmaydi)
NEW_COLUMNS = {
    "chapters": {"published": "BOOLEAN NOT NULL DEFAULT 0"},
    "videos": {"optimized": "BOOLEAN NOT NULL DEFAULT 0"},
}


def _add_missing_columns(conn) -> None:
    insp = inspect(conn)
    for table, cols in NEW_COLUMNS.items():
        have = {c["name"] for c in insp.get_columns(table)}
        for name, ddl in cols.items():
            if name not in have:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))


async def seed(s: AsyncSession) -> None:
    """Boblar va savollarni seed/questions.json dan yuklaydi (faqat bo'sh bazaga)."""
    for k, v in DEFAULT_SETTINGS.items():
        if await s.get(Setting, k) is None:
            s.add(Setting(key=k, value=v))
    if (await s.execute(select(Chapter.id).limit(1))).first() is None:
        path = ROOT / "seed" / "questions.json"
        if path.exists():
            for ch in json.loads(path.read_text(encoding="utf-8")):
                c = Chapter(num=ch["num"], title=ch["title"], page=ch["start"] - 1)
                s.add(c)
                for q in ch["questions"]:
                    c.questions.append(Question(num=q["num"], image=q["image"], answer=q["answer"]))
    await s.commit()


async def get_settings(s: AsyncSession) -> dict[str, str]:
    rows = (await s.execute(select(Setting))).scalars().all()
    return {**DEFAULT_SETTINGS, **{r.key: r.value for r in rows}}
