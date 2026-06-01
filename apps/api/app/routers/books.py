import uuid

import logging

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import get_db
from app.models import Book, Chapter, User, Volume, WorldSetting
from app.services.training import TrainingService
from webnovel_prompts import PromptTemplate, render_template
from webnovel_shared.constants import TaskType
from webnovel_shared.genres import BOOK_GENRES, normalize_genre
from webnovel_shared.schemas import (
    BookCreate,
    BookOut,
    BookRuleAnalyticsChapter,
    BookRuleAnalyticsOut,
    RulePackOut,
    BookUpdate,
    GenreCatalogOut,
    GenreItem,
    GenreSuggestOut,
    GenreSuggestRequest,
    TitleSuggestOut,
    TitleSuggestRequest,
    NarrativeLogicOut,
    NovelConfig,
    ChapterImportOut,
    StyleBootstrapRequest,
    StyleProfileOut,
    WorldSettingOut,
    WorldSettingUpdate,
)
from app.services.book_export import (
    build_book_export,
    build_outline_export,
    content_disposition_attachment,
)
from app.services.book_import import detect_import_format, import_chapters_into_book, parse_import_bytes
from app.services.genre_suggest import suggest_genre
from app.services.title_suggest import suggest_titles
from app.services.outline_manage import purge_book_for_delete
from app.services.chapter_diagnosis import ChapterDiagnosisService, DIAGNOSIS_VERSION
from app.services.novel_rule_engine import (
    RULE_ENGINE_VERSION,
    auto_build_and_save_novel_config,
    get_novel_config,
    save_novel_config,
)
from app.services.narrative_logic import (
    ensure_narrative_logic,
    extract_reference_works,
    format_narrative_logic_text,
    get_stored_logic,
    study_narrative_logic,
    save_narrative_logic,
)
from sqlalchemy.exc import IntegrityError
from app.services.router_factory import get_model_router
import json

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/books", tags=["books"])


@router.post("", response_model=BookOut)
async def create_book(
    body: BookCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = Book(
        user_id=user.id,
        title=body.title,
        genre=normalize_genre(body.genre),
        target_words=body.target_words,
        logline=body.logline,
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
        title="第一章",
        outline_snapshot={
            "core_events": ["开篇引入主角"],
            "shuangdian_type": "实力展示",
            "emotion_curve": ["压抑", "爆发"],
            "target_words": 3000,
        },
    )
    db.add(ch)
    return _book_out(book)


@router.get("", response_model=list[BookOut])
async def list_books(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    query = select(Book).order_by(Book.created_at.desc())
    if user.role != "admin":
        query = query.where(Book.user_id == user.id)
    result = await db.execute(query)
    return [_book_out(b) for b in result.scalars().all()]


@router.get("/genres", response_model=GenreCatalogOut)
async def list_genres(_user: User = Depends(get_current_user)):
    return GenreCatalogOut(genres=[GenreItem(label=g["label"], description=g["description"]) for g in BOOK_GENRES])


@router.post("/suggest-genre", response_model=GenreSuggestOut)
async def suggest_genre_endpoint(
    body: GenreSuggestRequest,
    _user: User = Depends(get_current_user),
):
    router = get_model_router()
    try:
        result = await suggest_genre(router, logline=body.logline, title=body.title)
    except Exception as e:
        raise HTTPException(502, detail=f"类型推荐失败：{e}") from e
    return GenreSuggestOut(**result)


@router.post("/suggest-title", response_model=TitleSuggestOut)
async def suggest_title_endpoint(
    body: TitleSuggestRequest,
    _user: User = Depends(get_current_user),
):
    router = get_model_router()
    try:
        result = await suggest_titles(
            router,
            logline=body.logline,
            genre=body.genre,
            current_title=body.title,
        )
    except Exception as e:
        raise HTTPException(502, detail=f"书名推荐失败：{e}") from e
    return TitleSuggestOut(**result)


@router.get("/{book_id}/export")
async def export_book_chapters(
    book_id: uuid.UUID,
    format: str = Query("txt", pattern="^(txt|md|docx)$"),
    only_generated: bool = Query(True, description="仅导出有正文内容的章节"),
    chapter_ids: list[uuid.UUID] | None = Query(
        None,
        description="可重复传入 chapter_ids，仅导出指定章节；结果仍按章节序号排序",
    ),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _get_book(db, book_id, user.id)
    result = await db.execute(
        select(Chapter).where(Chapter.book_id == book.id).order_by(Chapter.order_index)
    )
    chapters = list(result.scalars().all())
    requested_ids = set(chapter_ids or [])
    if requested_ids:
        chapters = [c for c in chapters if c.id in requested_ids]
        if len(chapters) != len(requested_ids):
            raise HTTPException(400, detail="所选章节不存在或不属于本书")
    if only_generated:
        from app.services.book_export import chapter_plain

        chapters = [c for c in chapters if chapter_plain(c)]
    if not chapters:
        raise HTTPException(400, detail="没有可导出的章节正文，请先生成或撰写章节")
    try:
        data, filename, media_type = build_book_export(book, chapters, format)
    except ValueError as e:
        raise HTTPException(400, detail=str(e)) from e
    except Exception as e:
        logger.exception("export book_id=%s format=%s", book_id, format)
        raise HTTPException(500, detail=f"导出失败：{e}") from e
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": content_disposition_attachment(filename)},
    )


MAX_IMPORT_BYTES = 20 * 1024 * 1024


@router.post("/{book_id}/import-chapters", response_model=ChapterImportOut)
async def import_book_chapters(
    book_id: uuid.UUID,
    file: UploadFile = File(..., description="TXT / Markdown / DOCX 章节文件"),
    mode: str = Query("append", pattern="^(append|replace)$", description="append=追加到末尾；replace=替换全部章节"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """从 TXT / Markdown / DOCX 导入章节正文。"""
    await _get_book(db, book_id, user.id)
    raw = await file.read()
    if not raw:
        raise HTTPException(400, detail="上传文件为空")
    if len(raw) > MAX_IMPORT_BYTES:
        raise HTTPException(400, detail="文件过大，请控制在 20MB 以内")

    fmt = detect_import_format(file.filename or "", file.content_type)
    try:
        parsed = parse_import_bytes(raw, fmt)
        imported_count, created = await import_chapters_into_book(db, book_id, parsed, mode=mode)
    except ValueError as e:
        raise HTTPException(400, detail=str(e)) from e
    except Exception as e:
        logger.exception("import book_id=%s mode=%s filename=%s", book_id, mode, file.filename)
        raise HTTPException(500, detail=f"导入失败：{e}") from e

    skipped = max(0, len(parsed) - imported_count)
    message = f"已导入 {imported_count} 章" + ("，并替换原有章节" if mode == "replace" else "")
    return ChapterImportOut(
        message=message,
        imported=imported_count,
        skipped=skipped,
        mode=mode,
        chapter_ids=[ch.id for ch in created],
    )


@router.get("/{book_id}/export-outline")
async def export_book_outline(
    book_id: uuid.UUID,
    format: str = Query("txt", pattern="^(txt|md|docx)$"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """导出全书目录大纲（分卷分章、爽点、核心事件等，不含正文）。"""
    book = await _get_book(db, book_id, user.id)
    vol_r = await db.execute(
        select(Volume).where(Volume.book_id == book.id).order_by(Volume.order_index)
    )
    volumes = list(vol_r.scalars().all())
    ch_r = await db.execute(
        select(Chapter).where(Chapter.book_id == book.id).order_by(Chapter.order_index)
    )
    chapters = list(ch_r.scalars().all())
    try:
        data, filename, media_type = build_outline_export(book, volumes, chapters, format)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.exception("export outline book_id=%s format=%s", book_id, format)
        raise HTTPException(status_code=500, detail=f"目录大纲导出失败：{e}") from e
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": content_disposition_attachment(filename)},
    )


@router.get("/{book_id}", response_model=BookOut)
async def get_book(book_id: uuid.UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    book = await _get_book(db, book_id, user.id)
    return _book_out(book)


@router.patch("/{book_id}", response_model=BookOut)
async def update_book(
    book_id: uuid.UUID,
    body: BookUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _get_book(db, book_id, user.id)
    for field, value in body.model_dump(exclude_unset=True).items():
        if field == "genre" and value is not None:
            value = normalize_genre(str(value))
        setattr(book, field, value)
    await db.flush()
    return _book_out(book)


@router.get("/{book_id}/novel-config", response_model=NovelConfig)
async def get_book_novel_config(
    book_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _get_book(db, book_id, user.id)
    return get_novel_config(book)


@router.put("/{book_id}/novel-config", response_model=NovelConfig)
async def update_book_novel_config(
    book_id: uuid.UUID,
    body: NovelConfig,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _get_book(db, book_id, user.id)
    config = save_novel_config(book, body)
    await db.flush()
    return config


@router.post("/{book_id}/novel-config/auto-build", response_model=NovelConfig)
async def auto_build_book_novel_config(
    book_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _get_book(db, book_id, user.id)
    config = auto_build_and_save_novel_config(book)
    await db.flush()
    return config


@router.get("/{book_id}/diagnosis/rule-pack", response_model=RulePackOut)
async def get_book_diagnosis_rule_pack(
    book_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _get_book(db, book_id, user.id)
    svc = ChapterDiagnosisService(db)
    return svc.rule_pack_for_book(book)


@router.get("/{book_id}/rule-analytics", response_model=BookRuleAnalyticsOut)
async def get_book_rule_analytics(
    book_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _get_book(db, book_id, user.id)
    result = await db.execute(
        select(Chapter).where(Chapter.book_id == book.id).order_by(Chapter.order_index)
    )
    chapters = list(result.scalars().all())
    rows: list[BookRuleAnalyticsChapter] = []
    issue_counts: dict[str, int] = {}
    severity_counts: dict[str, int] = {}
    checked_count = 0
    passed_count = 0
    generated_count = 0
    unchecked: list[BookRuleAnalyticsChapter] = []
    mismatched: list[BookRuleAnalyticsChapter] = []

    for ch in chapters:
        meta = ch.generation_meta or {}
        has_content = bool((ch.content or "").strip())
        if has_content:
            generated_count += 1
        snap = meta.get("diagnosis_snapshot") if isinstance(meta, dict) else None
        if isinstance(snap, dict) and snap.get("issues"):
            issues = [i for i in snap["issues"] if isinstance(i, dict)]
            checked = bool(snap.get("checked_at") or meta.get("rule_engine_version"))
            pace_passed = bool(snap.get("passed", True))
        else:
            issues_raw = meta.get("pace_issues") if isinstance(meta, dict) else []
            issues = [i for i in issues_raw if isinstance(i, dict)] if isinstance(issues_raw, list) else []
            checked = bool(meta.get("rule_engine_version")) if isinstance(meta, dict) else False
            pace_passed = bool(meta.get("pace_passed", True)) if isinstance(meta, dict) else True
        if checked:
            checked_count += 1
        if checked and pace_passed:
            passed_count += 1
        blocking = 0
        warning = 0
        for issue in issues:
            category = str(issue.get("category") or "unknown")
            severity = str(issue.get("severity") or "warn")
            if severity == "error":
                severity = "block"
            issue_counts[category] = issue_counts.get(category, 0) + 1
            severity_counts[severity] = severity_counts.get(severity, 0) + 1
            if severity in ("block", "error"):
                blocking += 1
            elif severity in ("warn", "warning"):
                warning += 1
        diag_ver = str(snap.get("version") or "") if isinstance(snap, dict) else ""
        legacy_ver = str(meta.get("rule_engine_version") or "") if isinstance(meta, dict) else ""
        version_label = diag_ver or legacy_ver
        row = BookRuleAnalyticsChapter(
            chapter_id=ch.id,
            order_index=ch.order_index,
            title=ch.title or f"第{ch.order_index}章",
            has_content=has_content,
            checked=checked,
            pace_passed=pace_passed,
            issue_count=len(issues),
            blocking_count=blocking,
            warning_count=warning,
            rule_engine_version=version_label,
        )
        rows.append(row)
        if has_content and not checked:
            unchecked.append(row)
        if checked and diag_ver and diag_ver != DIAGNOSIS_VERSION:
            mismatched.append(row)
        elif checked and not diag_ver and legacy_ver and legacy_ver != RULE_ENGINE_VERSION:
            mismatched.append(row)

    pass_rate = passed_count / checked_count if checked_count else 0.0
    return BookRuleAnalyticsOut(
        book_id=book.id,
        chapter_count=len(chapters),
        generated_count=generated_count,
        checked_count=checked_count,
        passed_count=passed_count,
        pass_rate=round(pass_rate, 3),
        issue_counts=issue_counts,
        severity_counts=severity_counts,
        unchecked_chapters=unchecked,
        version_mismatch_chapters=mismatched,
        chapters=rows,
    )


@router.delete("/{book_id}", status_code=204)
async def delete_book(
    book_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _get_book(db, book_id, user.id)
    try:
        await purge_book_for_delete(db, book_id)
        await db.execute(delete(Book).where(Book.id == book.id))
    except IntegrityError as e:
        await db.rollback()
        logger.warning("delete_book integrity error book_id=%s: %s", book_id, e)
        raise HTTPException(
            status_code=409,
            detail="无法删除该书籍，仍存在关联数据，请稍后重试或联系支持",
        ) from e
    except Exception as e:
        await db.rollback()
        logger.exception("delete_book failed book_id=%s", book_id)
        raise HTTPException(
            status_code=500,
            detail=f"删除书籍失败：{e}",
        ) from e
    return Response(status_code=204)


@router.post("/{book_id}/style/bootstrap", response_model=StyleProfileOut)
async def style_bootstrap(
    book_id: uuid.UUID,
    body: StyleBootstrapRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_book(db, book_id, user.id)
    svc = TrainingService(db)
    profile = await svc.bootstrap_style(book_id, body.fragments)
    return StyleProfileOut(
        id=profile.id,
        book_id=profile.book_id,
        constraints=profile.constraints,
        few_shot_ids=profile.few_shot_ids or [],
    )


@router.get("/{book_id}/narrative-logic", response_model=NarrativeLogicOut)
async def get_narrative_logic(
    book_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _get_book(db, book_id, user.id)
    logic = get_stored_logic(book)
    meta = book.metadata_ or {}
    logic_dict = logic or {}
    return NarrativeLogicOut(
        studied=logic is not None,
        studied_at=meta.get("narrative_logic_studied_at"),
        logic=logic_dict,
        reference_works=extract_reference_works(logic_dict),
    )


@router.post("/{book_id}/narrative-logic/study", response_model=NarrativeLogicOut)
async def study_narrative_logic_endpoint(
    book_id: uuid.UUID,
    force: bool = Query(False, description="为 true 时重新学习并覆盖已有逻辑观"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _get_book(db, book_id, user.id)
    try:
        if force:
            logic = await study_narrative_logic(db, book)
            await save_narrative_logic(db, book, logic)
        else:
            logic = await ensure_narrative_logic(db, book)
    except Exception as e:
        raise HTTPException(502, detail=f"叙事逻辑观学习失败：{e}") from e
    meta = book.metadata_ or {}
    return NarrativeLogicOut(
        studied=True,
        studied_at=meta.get("narrative_logic_studied_at"),
        logic=logic,
        reference_works=extract_reference_works(logic),
    )


@router.post("/{book_id}/world/generate", response_model=WorldSettingOut)
async def generate_world(
    book_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _get_book(db, book_id, user.id)
    try:
        logic = await ensure_narrative_logic(db, book)
    except Exception as e:
        raise HTTPException(502, detail=f"学习参考作品、建立逻辑观失败：{e}") from e
    router = get_model_router()
    prompt = render_template(
        PromptTemplate.WORLD_GENERATE,
        title=book.title,
        genre=book.genre,
        logline=book.logline,
        narrative_logic_text=format_narrative_logic_text(logic),
    )
    resp = await router.complete(
        TaskType.WORLD_GENERATE,
        [{"role": "user", "content": prompt}],
        response_format={"type": "json_object"},
    )
    data = json.loads(resp.content)
    result = await db.execute(select(WorldSetting).where(WorldSetting.book_id == book_id))
    ws = result.scalar_one_or_none()
    if ws:
        ws.era_background = data.get("era_background", "")
        ws.power_system = data.get("power_system", {})
        ws.factions = data.get("factions", [])
        ws.key_rules = data.get("key_rules", [])
    else:
        ws = WorldSetting(
            book_id=book_id,
            era_background=data.get("era_background", ""),
            power_system=data.get("power_system", {}),
            factions=data.get("factions", []),
            key_rules=data.get("key_rules", []),
        )
        db.add(ws)
    await db.flush()
    return WorldSettingOut(
        id=ws.id,
        book_id=ws.book_id,
        era_background=ws.era_background,
        power_system=ws.power_system,
        factions=ws.factions,
        key_rules=ws.key_rules,
    )


@router.patch("/{book_id}/world", response_model=WorldSettingOut)
async def update_world(
    book_id: uuid.UUID,
    body: WorldSettingUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_book(db, book_id, user.id)
    result = await db.execute(select(WorldSetting).where(WorldSetting.book_id == book_id))
    ws = result.scalar_one_or_none()
    if not ws:
        ws = WorldSetting(book_id=book_id)
        db.add(ws)
    if body.era_background is not None:
        ws.era_background = body.era_background
    if body.power_system is not None:
        ws.power_system = body.power_system
    if body.factions is not None:
        ws.factions = body.factions
    if body.key_rules is not None:
        ws.key_rules = body.key_rules
    await db.flush()
    return WorldSettingOut(
        id=ws.id,
        book_id=ws.book_id,
        era_background=ws.era_background,
        power_system=ws.power_system,
        factions=ws.factions,
        key_rules=ws.key_rules,
    )


@router.get("/{book_id}/world", response_model=WorldSettingOut | None)
async def get_world(book_id: uuid.UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await _get_book(db, book_id, user.id)
    result = await db.execute(select(WorldSetting).where(WorldSetting.book_id == book_id))
    ws = result.scalar_one_or_none()
    if not ws:
        return None
    return WorldSettingOut(
        id=ws.id,
        book_id=ws.book_id,
        era_background=ws.era_background,
        power_system=ws.power_system,
        factions=ws.factions,
        key_rules=ws.key_rules,
    )


async def _get_book(db: AsyncSession, book_id: uuid.UUID, user_id: uuid.UUID) -> Book:
    role_result = await db.execute(select(User.role).where(User.id == user_id))
    is_admin = role_result.scalar_one_or_none() == "admin"
    query = select(Book).where(Book.id == book_id)
    if not is_admin:
        query = query.where(Book.user_id == user_id)
    result = await db.execute(query)
    book = result.scalar_one_or_none()
    if not book:
        raise HTTPException(404, "Book not found")
    return book


def _book_out(book: Book) -> BookOut:
    return BookOut(
        id=book.id,
        title=book.title,
        genre=book.genre,
        target_words=book.target_words,
        logline=book.logline,
        metadata=book.metadata_ or {},
        created_at=book.created_at,
    )
