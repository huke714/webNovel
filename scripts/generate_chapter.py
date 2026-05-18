#!/usr/bin/env python3
"""CLI to verify chapter generation pipeline without frontend."""

import asyncio
import os
import sys
import uuid

# Add monorepo paths
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "apps", "api"))
sys.path.insert(0, os.path.join(ROOT, "packages", "shared"))
sys.path.insert(0, os.path.join(ROOT, "packages", "prompts"))
sys.path.insert(0, os.path.join(ROOT, "packages", "model-router"))

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models import Book, Chapter, User, Volume
from app.services.generation import GenerationService
from webnovel_shared.schemas import ChapterGenerateRequest


async def main():
    db_url = os.getenv("DATABASE_URL", "postgresql+asyncpg://webnovel:webnovel@localhost:5432/webnovel")
    engine = create_async_engine(db_url)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with factory() as db:
        from app.auth import DEV_USER_ID

        book = Book(
            user_id=DEV_USER_ID,
            title="CLI测试书",
            genre="玄幻",
            logline="少年偶得神秘传承，踏上逆袭之路。",
        )
        db.add(book)
        await db.flush()
        vol = Volume(book_id=book.id, title="第一卷", order_index=0)
        db.add(vol)
        await db.flush()
        ch = Chapter(
            book_id=book.id,
            volume_id=vol.id,
            order_index=1,
            title="第一章 觉醒",
            outline_snapshot={
                "core_events": ["主角遭遇羞辱", "获得传承", "初次展露实力"],
                "shuangdian_type": "打脸",
                "emotion_curve": ["压抑", "爆发", "余韵"],
            },
        )
        db.add(ch)
        await db.commit()

        print(f"Book: {book.id}, Chapter: {ch.id}")
        svc = GenerationService(db)
        req = ChapterGenerateRequest(stream=False, temp_guidance="重点写打脸节奏")
        try:
            result = await svc.generate(ch.id, req)
            print(f"Title: {result.title}")
            print(f"Summary: {result.summary}")
            print(f"Content preview: {result.content[:500]}...")
        except Exception as e:
            print(f"Generation failed (API key may be missing): {e}")
        await db.commit()


if __name__ == "__main__":
    asyncio.run(main())
