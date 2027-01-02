import json
from collections.abc import AsyncIterator

from sqlalchemy import inspect, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from .config import DEFAULT_SETTINGS, ROOT, settings
from .models import ARCHIVE_OFFSET, Base, Chapter, Question, Setting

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
    "users": {"ig_opened": "BOOLEAN NOT NULL DEFAULT 0"},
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
    """Sozlamalar va aralash variantlarni (seed/variants.json, har birida 10 savol) yuklaydi. Har variant bir marta
    yuklanadi, boshida yopiq; borlariga tegilmaydi. Bazada eski kitob testlari bo'lsa, ular arxivlanadi: raqami +1000, yopiq.
    Yozuvlar o'chirilmaydi — o'tgan olimpiadalar natijalari o'sha savollarga bog'langan."""
    for k, v in DEFAULT_SETTINGS.items():
        if await s.get(Setting, k) is None:
            s.add(Setting(key=k, value=v))
    path = ROOT / "seed" / "variants.json"
    if not path.exists():  # jim o'tib ketmasin: variantlarsiz yoki eski testlar bilan ishga tushib qolardi
        raise RuntimeError(f"Variantlar fayli topilmadi: {path}")
    chapters = (await s.execute(select(Chapter))).scalars().all()
    if await s.get(Setting, "variants_loaded") is None:  # birinchi marta: bazadagi hamma test — eski kitob testlari
        for c in chapters:
            c.num += ARCHIVE_OFFSET
            c.published = False
        s.add(Setting(key="variants_loaded", value="1"))
    elif await s.get(Setting, "archive_1000") is None:  # arxiv avval 101–125 raqamda edi, endi u yerda yangi variantlar
        for c in chapters:
            if 100 < c.num <= 200:
                c.num += ARCHIVE_OFFSET - 100
    if await s.get(Setting, "archive_1000") is None:
        s.add(Setting(key="archive_1000", value="1"))
    await s.flush()
    have = {c.num for c in chapters}
    for v in json.loads(path.read_text(encoding="utf-8")):
        if v["num"] not in have:
            s.add(Chapter(num=v["num"], title=v["title"], page=0, questions=[Question(**q) for q in v["questions"]]))
    await s.commit()


async def get_settings(s: AsyncSession) -> dict[str, str]:
    rows = (await s.execute(select(Setting))).scalars().all()
    return {**DEFAULT_SETTINGS, **{r.key: r.value for r in rows}}
