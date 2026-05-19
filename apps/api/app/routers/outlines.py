import uuid

from fastapi import APIRouter, Body, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import get_db
from app.models import Book, Chapter, User
from app.services.outline_generate import generate_outline_for_book, revise_outline_for_book
from app.services.outline_manage import (
    add_manual_chapter,
    clear_outline,
    create_starter_chapter,
    delete_chapter_and_renumber,
    ensure_chapter_placeholders,
)
from app.services.outline_plan import (
    create_outline_plan,
    generate_outline_plan_step,
    get_stored_outline_plan,
    save_outline_plan,
    sync_plan_step_statuses,
)
from app.services.peer_review import review_book_outline
from webnovel_shared.schemas import PeerReviewReport

router = APIRouter(prefix="/books/{book_id}/outline", tags=["outlines"])


class ReorderItem(BaseModel):
    chapter_id: uuid.UUID
    order_index: int


class ReorderRequest(BaseModel):
    chapters: list[ReorderItem]


class ManualChapterCreate(BaseModel):
    title: str = Field("新章节", max_length=200)
    insert_after: int | None = Field(
        None,
        ge=0,
        description="插入到第 N 章之后；0 表示插到全书最前；不传则追加到末尾",
    )


class ManualChapterOut(BaseModel):
    chapter_id: uuid.UUID
    order_index: int
    title: str


class OutlineGenerateRequest(BaseModel):
    replace: bool = Field(True, description="生成前是否清空现有分卷与章节")
    chapter_count: int | None = Field(
        None,
        ge=5,
        le=300,
        description="目标章节总数（5–300）；不传则由模型自行安排",
    )
    user_feedback: str = Field("", max_length=8000, description="生成/重做时的补充指引")


class OutlineReviseRequest(BaseModel):
    user_feedback: str = Field(..., min_length=1, max_length=8000)
    refresh_foreshadowings: bool = Field(
        True, description="是否根据新大纲重新规划伏笔（全书模式会替换全部；后续模式保留前序伏笔）"
    )
    from_order_index: int | None = Field(
        None,
        ge=1,
        description="从第几章起修订（含）；此前章节大纲与正文锁定",
    )
    auto_from_after_written: bool = Field(
        False,
        description="自动从最后一章有正文/摘要的下一章开始修订",
    )


class OutlineReviseOut(BaseModel):
    message: str
    chapter_count: int
    revised_chapter_count: int = 0
    revised_from_order: int = 1
    foreshadowings_updated: int = 0


class OutlineResetOut(BaseModel):
    message: str
    removed_chapters: int
    starter_chapter_id: uuid.UUID | None = None


class OutlineGenerateOut(BaseModel):
    message: str
    chapter_count: int
    replaced: bool
    target_chapter_count: int | None = None


class OutlinePlanBuildRequest(BaseModel):
    chapter_count: int = Field(
        ...,
        ge=5,
        le=300,
        description="全书目标章节数（5–300）",
    )
    user_feedback: str = Field(
        "",
        max_length=8000,
        description="可选：对阶段拆分的补充说明（非必填）",
    )


class OutlinePlanStepOut(BaseModel):
    index: int
    start: int
    end: int
    theme: str
    chapter_count: int
    status: str
    generated_at: str | None = None
    milestones: list[str] = Field(default_factory=list)
    closing_hook: str = ""


class OutlinePlanOut(BaseModel):
    target_chapter_count: int
    extra_feedback: str = ""
    steps: list[OutlinePlanStepOut]
    max_generated_order: int = 0
    foreshadowings_count: int | None = None
    created_at: str | None = None
    updated_at: str | None = None


class OutlinePlanStepGenerateRequest(BaseModel):
    preserve_prior_chapters: bool = Field(
        True,
        description="为 true 时仅替换本阶段章节，保留第 1 章至本阶段起点前一章；"
        "为 false 时从本阶段起点起清空至全书末尾（阶段 1 且首次生成时可清空全书）",
    )


class OutlinePlanStepGenerateOut(BaseModel):
    message: str
    step_index: int
    start: int
    end: int
    generated_count: int
    removed_in_stage: int = 0
    preserved_prior_count: int = 0
    preserve_prior_chapters: bool = True
    book_chapter_count: int
    target_chapter_count: int | None = None
    all_steps_done: bool = False
    foreshadowings_count: int = 0
    plan: OutlinePlanOut | None = None


async def _assert_book(db: AsyncSession, book_id: uuid.UUID, user_id: uuid.UUID) -> Book:
    result = await db.execute(select(Book).where(Book.id == book_id, Book.user_id == user_id))
    book = result.scalar_one_or_none()
    if not book:
        raise HTTPException(404, "Book not found")
    return book


@router.post("/peer-review", response_model=PeerReviewReport)
async def outline_peer_review(
    book_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """多 AI 并行评审全书大纲（主创作模型不参与）。"""
    await _assert_book(db, book_id, user.id)
    try:
        return await review_book_outline(db, book_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"大纲多 AI 评审失败：{e}") from e


def _plan_to_out(plan: dict) -> OutlinePlanOut:
    steps_raw = plan.get("steps") or []
    steps = [
        OutlinePlanStepOut(
            index=int(s.get("index") or i + 1),
            start=int(s["start"]),
            end=int(s["end"]),
            theme=str(s.get("theme") or ""),
            chapter_count=int(s.get("chapter_count") or max(0, int(s["end"]) - int(s["start"]) + 1)),
            status=str(s.get("status") or "pending"),
            generated_at=s.get("generated_at"),
            milestones=[
                str(m) for m in (s.get("milestones") or []) if str(m).strip()
            ][:8],
            closing_hook=str(s.get("closing_hook") or ""),
        )
        for i, s in enumerate(steps_raw)
        if isinstance(s, dict)
    ]
    return OutlinePlanOut(
        target_chapter_count=int(plan.get("target_chapter_count") or 0),
        extra_feedback=str(plan.get("extra_feedback") or ""),
        steps=steps,
        max_generated_order=int(plan.get("max_generated_order") or 0),
        foreshadowings_count=plan.get("foreshadowings_count"),
        created_at=plan.get("created_at"),
        updated_at=plan.get("updated_at"),
    )


@router.get("/plan", response_model=OutlinePlanOut | None)
async def get_outline_plan(
    book_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _assert_book(db, book_id, user.id)
    plan = get_stored_outline_plan(book)
    if not plan:
        return None
    plan = await sync_plan_step_statuses(db, book_id, plan)
    save_outline_plan(book, plan)
    await db.flush()
    return _plan_to_out(plan)


@router.post("/plan/build", response_model=OutlinePlanOut)
async def build_outline_plan(
    book_id: uuid.UUID,
    body: OutlinePlanBuildRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """按目标章数与世界观，由 AI 拆分阶段并保存生成计划。"""
    book = await _assert_book(db, book_id, user.id)
    try:
        plan = await create_outline_plan(
            db,
            book,
            chapter_count=body.chapter_count,
            user_feedback=body.user_feedback,
        )
    except ValueError as e:
        msg = str(e)
        if "not found" in msg.lower():
            raise HTTPException(404, msg) from e
        raise HTTPException(status_code=400, detail=msg) from e
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"阶段拆分失败：{e}") from e
    return _plan_to_out(plan)


@router.post("/plan/steps/{step_index}/generate", response_model=OutlinePlanStepGenerateOut)
async def generate_outline_plan_step_endpoint(
    book_id: uuid.UUID,
    step_index: int,
    body: OutlinePlanStepGenerateRequest = Body(default_factory=OutlinePlanStepGenerateRequest),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """仅生成计划中某一阶段的大纲（如第 1 阶段 1~30 章）。"""
    await _assert_book(db, book_id, user.id)
    if step_index < 1 or step_index > 50:
        raise HTTPException(status_code=400, detail="阶段序号无效")
    try:
        result = await generate_outline_plan_step(
            db,
            book_id,
            user.id,
            step_index,
            preserve_prior_chapters=body.preserve_prior_chapters,
        )
    except ValueError as e:
        msg = str(e)
        if "not found" in msg.lower():
            raise HTTPException(404, msg) from e
        raise HTTPException(status_code=400, detail=msg) from e
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"阶段大纲生成失败：{e}") from e
    plan_out = _plan_to_out(result["plan"]) if isinstance(result.get("plan"), dict) else None
    return OutlinePlanStepGenerateOut(
        message=result["message"],
        step_index=result["step_index"],
        start=result["start"],
        end=result["end"],
        generated_count=result["generated_count"],
        removed_in_stage=result.get("removed_in_stage", 0),
        preserved_prior_count=result.get("preserved_prior_count", 0),
        preserve_prior_chapters=result.get("preserve_prior_chapters", True),
        book_chapter_count=result["book_chapter_count"],
        target_chapter_count=result.get("target_chapter_count"),
        all_steps_done=result.get("all_steps_done", False),
        foreshadowings_count=result.get("foreshadowings_count", 0),
        plan=plan_out,
    )


@router.post("/reset", response_model=OutlineResetOut)
async def reset_outline(
    book_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """清空本书大纲与全部章节，并创建空白第一章。"""
    await _assert_book(db, book_id, user.id)
    removed = await clear_outline(db, book_id)
    starter = await create_starter_chapter(db, book_id)
    return OutlineResetOut(
        message="outline reset",
        removed_chapters=removed,
        starter_chapter_id=starter.id,
    )


@router.post("/generate", response_model=OutlineGenerateOut)
async def generate_outline(
    book_id: uuid.UUID,
    body: OutlineGenerateRequest = Body(default_factory=OutlineGenerateRequest),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """AI 展开分卷分章大纲。默认先清空现有章节（replace=true）。"""
    await _assert_book(db, book_id, user.id)
    replace = body.replace
    if replace:
        await clear_outline(db, book_id)
    try:
        count = await generate_outline_for_book(
            db,
            book_id,
            user.id,
            chapter_count=body.chapter_count,
            user_feedback=body.user_feedback,
        )
    except ValueError as e:
        if replace:
            await create_starter_chapter(db, book_id)
        msg = str(e)
        if "not found" in msg.lower():
            raise HTTPException(404, msg) from e
        raise HTTPException(status_code=400, detail=msg) from e
    except Exception as e:
        if replace:
            await create_starter_chapter(db, book_id)
        raise HTTPException(502, detail=f"大纲生成失败：{e}") from e
    if count == 0:
        starter = await create_starter_chapter(db, book_id)
        return OutlineGenerateOut(
            message="模型未返回章节，已创建空白第一章",
            chapter_count=1,
            replaced=replace,
            target_chapter_count=body.chapter_count,
        )
    target = body.chapter_count
    if target is not None and count != target:
        msg = f"已生成 {count} 章（目标 {target} 章，已自动补全或裁剪）"
    else:
        msg = f"outline created ({count} chapters)"
    return OutlineGenerateOut(
        message=msg,
        chapter_count=count,
        replaced=replace,
        target_chapter_count=body.chapter_count,
    )


@router.post("/revise", response_model=OutlineReviseOut)
async def revise_outline(
    book_id: uuid.UUID,
    body: OutlineReviseRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """根据作者意见修正现有大纲（保留章节结构与已写正文）。"""
    await _assert_book(db, book_id, user.id)
    try:
        total, revised, fs_count, from_order = await revise_outline_for_book(
            db,
            book_id,
            user.id,
            body.user_feedback,
            refresh_foreshadowings=body.refresh_foreshadowings,
            from_order_index=body.from_order_index,
            auto_from_after_written=body.auto_from_after_written,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        err = str(e)
        if "JSON" in err or "json" in err.lower():
            raise HTTPException(status_code=502, detail=err) from e
        raise HTTPException(status_code=502, detail=f"大纲修正失败：{e}") from e
    if from_order > 1:
        msg = f"已锁定前 {from_order - 1} 章，修订第 {from_order} 章起共 {revised} 章大纲"
    else:
        msg = f"已根据意见修订全书 {revised} 章大纲"
    if body.refresh_foreshadowings and fs_count:
        msg += f"，并更新 {fs_count} 条伏笔"
    elif body.refresh_foreshadowings and from_order <= 1:
        msg += "（伏笔列表已清空或未返回新伏笔）"
    return OutlineReviseOut(
        message=msg,
        chapter_count=total,
        revised_chapter_count=revised,
        revised_from_order=from_order,
        foreshadowings_updated=fs_count,
    )


@router.post("/regenerate", response_model=OutlineGenerateOut)
async def regenerate_outline(
    book_id: uuid.UUID,
    body: OutlineGenerateRequest = Body(default_factory=OutlineGenerateRequest),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """重置并重新 AI 生成大纲（等同 generate replace=true）。"""
    return await generate_outline(
        book_id,
        OutlineGenerateRequest(
            replace=True,
            chapter_count=body.chapter_count,
            user_feedback=body.user_feedback,
        ),
        user,
        db,
    )


class EnsureChapterSlotsRequest(BaseModel):
    chapter_count: int | None = Field(
        None,
        ge=1,
        le=300,
        description="目标章节总数；不传则使用阶段计划或书籍 metadata",
    )


class EnsureChapterSlotsOut(BaseModel):
    chapter_count: int
    created: int


@router.post("/chapters/ensure-slots", response_model=EnsureChapterSlotsOut)
async def ensure_outline_chapter_slots(
    book_id: uuid.UUID,
    body: EnsureChapterSlotsRequest = Body(default_factory=EnsureChapterSlotsRequest),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """按目标章节数补齐占位章（无 AI 目录），便于逐章慢写。"""
    result = await db.execute(select(Book).where(Book.id == book_id, Book.user_id == user.id))
    book = result.scalar_one_or_none()
    if not book:
        raise HTTPException(404, "Book not found")
    target = body.chapter_count
    if target is None:
        plan = get_stored_outline_plan(book)
        if plan and plan.get("target_chapter_count"):
            target = int(plan["target_chapter_count"])
        else:
            meta = book.metadata_ or {}
            raw = meta.get("target_chapter_count")
            target = int(raw) if isinstance(raw, (int, float)) else None
    if target is None or target < 1:
        raise HTTPException(400, detail="请填写目标章节数，或先拆分阶段计划")
    before = await db.execute(select(Chapter).where(Chapter.book_id == book_id))
    prior = len(list(before.scalars().all()))
    total = await ensure_chapter_placeholders(db, book_id, target)
    meta = dict(book.metadata_ or {})
    meta["target_chapter_count"] = target
    book.metadata_ = meta
    await db.flush()
    return EnsureChapterSlotsOut(chapter_count=total, created=max(0, total - prior))


@router.post("/chapters", response_model=ManualChapterOut)
async def add_outline_chapter(
    book_id: uuid.UUID,
    body: ManualChapterCreate = Body(default_factory=ManualChapterCreate),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """手动在大纲目录中新增一章。"""
    await _assert_book(db, book_id, user.id)
    try:
        ch = await add_manual_chapter(
            db,
            book_id,
            title=body.title,
            insert_after=body.insert_after,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return ManualChapterOut(chapter_id=ch.id, order_index=ch.order_index, title=ch.title)


@router.delete("/chapters/{chapter_id}")
async def delete_outline_chapter(
    book_id: uuid.UUID,
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """从大纲目录删除一章（含正文时请先确认）。"""
    await _assert_book(db, book_id, user.id)
    try:
        remaining = await delete_chapter_and_renumber(db, book_id, chapter_id)
    except ValueError as e:
        msg = str(e)
        if "not found" in msg.lower():
            raise HTTPException(404, msg) from e
        raise HTTPException(status_code=400, detail=msg) from e
    return {"message": "chapter deleted", "remaining_chapters": remaining}


@router.patch("/reorder")
async def reorder_chapters(
    book_id: uuid.UUID,
    body: ReorderRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _assert_book(db, book_id, user.id)
    for item in body.chapters:
        result = await db.execute(select(Chapter).where(Chapter.id == item.chapter_id, Chapter.book_id == book_id))
        ch = result.scalar_one_or_none()
        if ch:
            ch.order_index = item.order_index
    return {"updated": len(body.chapters)}
