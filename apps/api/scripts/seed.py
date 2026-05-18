"""Seed inspiration templates and optional demo data."""

import asyncio
import uuid

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth import DEV_USER_ID, hash_password
from app.config import get_settings
from app.models import InspirationTemplate, User


TEMPLATES = [
    ("打脸", "拍卖会打脸", "众人嘲笑主角出价时，主角亮出至尊卡，全场寂静。", ["打脸", "拍卖"]),
    ("突破", "绝境突破", "生死关头，体内沉寂多年的血脉终于苏醒。", ["突破", "战斗"]),
    ("情感", "师徒决裂", "师父一句「你不配」，成为主角心中永远的刺。", ["情感", "反转"]),
]


async def seed():
    settings = get_settings()
    engine = create_async_engine(settings.database_url)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as db:
        from sqlalchemy import select

        r = await db.execute(select(User).where(User.id == DEV_USER_ID))
        if not r.scalar_one_or_none():
            db.add(
                User(
                    id=DEV_USER_ID,
                    email="dev@webnovel.local",
                    hashed_password=hash_password("dev"),
                    display_name="Dev Author",
                )
            )
        r = await db.execute(select(InspirationTemplate).limit(1))
        if not r.scalar_one_or_none():
            for cat, title, content, tags in TEMPLATES:
                db.add(InspirationTemplate(category=cat, title=title, content=content, tags=tags))
        await db.commit()
    print("Seed completed.")


if __name__ == "__main__":
    asyncio.run(seed())
