import json
import logging
import uuid

logger = logging.getLogger(__name__)

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from app.auth import get_current_user
from app.database import async_session_factory, get_db
from app.models import Book, Chapter, GenerationRun, User
from app.services.book_export import build_chapter_export, content_disposition_attachment
from app.services.chapter_clear import clear_chapter_content_and_sync
from app.services.chapter_reference_sync import sync_chapter_reference_after_save
from app.services.chapter_outline_sync import sync_chapter_outline_from_content
from app.services.peer_review import review_chapter, synthesize_creator_interpretation
from app.services.chapter_diagnosis import ChapterDiagnosisService
from app.services.chapter_diagnosis.issue_utils import (
    compute_health_score,
    diagnosis_to_consistency,
    diagnosis_to_pace,
    issues_from_meta,
)
from app.services.chapter_title import generate_chapter_title_from_content
from app.services.chapter_stage_context import _title_style_hint
from app.services.book_export import html_to_plain
from app.services.generation import GenerationService
from app.services.generation import NarrativeGateBlockedError
from app.config import get_settings
from app.services.router_factory import get_model_router
from app.services.memory import MemoryService
from app.services.polish import PolishService
from app.services.quality_evaluator import QualityEvaluator
from app.services.novel_rule_engine import enrich_outline_with_chapter_card, get_novel_config
from app.services.workbench_records import (
    create_ai_operation,
    save_context_snapshot,
    save_continuity_snapshot,
    save_diagnosis_report,
)
from webnovel_shared.schemas import (
    ChapterGenerateRequest,
    ChapterGenerateResult,
    ChapterTitleGenerateOut,
    ChapterClearOut,
    ChapterRegenerateRequest,
    ChapterPeerReviewRequest,
    CreatorInterpretationOut,
    PeerReviewSynthesizeRequest,
    ChapterOut,
    ChapterReferenceSyncOut,
    ChapterUpdateOut,
    PeerReviewReport,
    MemoryContextOut,
    PaceReportOut,
    PolishRequest,
    PolishResult,
    QualityReport,
    ChapterAnalytics,
    ConsistencyReportOut,
    DiagnosisFixApplyRequest,
    DiagnosisFixPreviewOut,
    DiagnosisFixPreviewRequest,
    DiagnosisFixRequest,
    DiagnosisInsight,
    DiagnosisReportOut,
    GenerationRunOut,
)

router = APIRouter(tags=["chapters"])


@router.get("/books/{book_id}/chapters", response_model=list[ChapterOut])
async def list_chapters(
    book_id: uuid.UUID,
    omit_content: bool = Query(False, description="省略正文，仅返回元数据（列表加载更快）"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _assert_book(db, book_id, user.id)
    result = await db.execute(
        select(Chapter).where(Chapter.book_id == book_id).order_by(Chapter.order_index)
    )
    return [_chapter_out(c, omit_content=omit_content) for c in result.scalars().all()]


@router.get("/chapters/{chapter_id}", response_model=ChapterOut)
async def get_chapter(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    return _chapter_out(ch)


@router.get("/chapters/{chapter_id}/export")
async def export_chapter(
    chapter_id: uuid.UUID,
    format: str = Query("txt", pattern="^(txt|md|docx)$"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """导出单章正文为 TXT / Markdown / Word。"""
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    book_r = await db.execute(select(Book).where(Book.id == ch.book_id))
    book = book_r.scalar_one_or_none()
    if not book:
        raise HTTPException(404, "Book not found")
    try:
        data, filename, media_type = build_chapter_export(book, ch, format)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"导出失败：{e}") from e
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": content_disposition_attachment(filename)},
    )


@router.patch("/chapters/{chapter_id}", response_model=ChapterUpdateOut)
async def update_chapter(
    chapter_id: uuid.UUID,
    body: dict,
    check_consistency: bool = Query(False, description="保存后自动章节诊断"),
    sync_reference: bool = Query(
        False,
        description="保存后根据正文生成本章摘要并同步大纲（写入记忆，不诊断）",
    ),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    if "title" in body:
        ch.title = body["title"]
    content_changed = False
    if "content" in body:
        ch.content = body["content"]
        content_changed = True
    if "outline_snapshot" in body:
        book_r = await db.execute(select(Book).where(Book.id == ch.book_id))
        book = book_r.scalar_one()
        ch.outline_snapshot = enrich_outline_with_chapter_card(
            book,
            ch,
            body["outline_snapshot"] or {},
            config=get_novel_config(book),
        )

    reference_sync: ChapterReferenceSyncOut | None = None
    has_body = bool((ch.content or "").strip())

    if content_changed and has_body:
        try:
            await MemoryService(db).reindex_chapter_memory(chapter_id)
        except Exception as e:
            logger.warning("chapter memory reindex after save failed chapter_id=%s: %s", chapter_id, e)

    diagnosis_payload = None
    if check_consistency and has_body:
        diagnosis = ChapterDiagnosisService(db)
        issues, metrics, summary = await diagnosis.run_and_persist(ch, ch.book_id, chapter_id, ch.content)
        diagnosis_payload = (issues, metrics, summary)
    elif sync_reference and has_body:
        try:
            result = await sync_chapter_reference_after_save(db, chapter_id)
            reference_sync = ChapterReferenceSyncOut(
                summary_updated=result.summary_updated,
                outline_synced=result.outline_synced,
                message=result.message,
            )
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"保存后同步参考信息失败：{e}") from e
        await db.refresh(ch)

    if content_changed and has_body:
        try:
            async with db.begin_nested():
                operation = await create_ai_operation(
                    db,
                    book_id=ch.book_id,
                    chapter_id=ch.id,
                    operation_type="manual_save",
                    product_label="手写保存",
                    audit_data={"check_consistency": check_consistency, "sync_reference": sync_reference},
                )
                await save_context_snapshot(db, ch, operation=operation, source="manual_save")
                await save_continuity_snapshot(db, ch, operation=operation, source="manual_save")
                if diagnosis_payload:
                    issues, metrics, summary = diagnosis_payload
                    await save_diagnosis_report(
                        db,
                        ch,
                        issues=issues,
                        metrics=metrics,
                        summary=summary,
                        score=compute_health_score(issues),
                        operation=operation,
                        extra={"source": "manual_save"},
                    )
        except Exception as e:
            logger.warning("workbench product snapshot after save failed chapter_id=%s: %s", chapter_id, e)

    await db.flush()
    await db.refresh(ch)
    return ChapterUpdateOut(chapter=_chapter_out(ch), reference_sync=reference_sync)


@router.post("/chapters/{chapter_id}/outline/enrich", response_model=ChapterOut)
async def enrich_chapter_outline_endpoint(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    book_r = await db.execute(select(Book).where(Book.id == ch.book_id))
    book = book_r.scalar_one()
    ch.outline_snapshot = enrich_outline_with_chapter_card(
        book,
        ch,
        ch.outline_snapshot or {},
        config=get_novel_config(book),
    )
    await db.flush()
    await db.refresh(ch)
    return _chapter_out(ch)


@router.post("/chapters/{chapter_id}/clear-content", response_model=ChapterClearOut)
async def clear_chapter_content_endpoint(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """清空本章正文，并同步清理摘要、向量记忆、生成记录、人物状态与伏笔关联等。"""
    await _get_chapter_owned(db, chapter_id, user.id)
    try:
        ch, stats = await clear_chapter_content_and_sync(db, chapter_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    await db.refresh(ch)
    return ChapterClearOut(chapter=_chapter_out(ch), stats=stats)


@router.post("/chapters/{chapter_id}/outline/sync-from-content", response_model=ChapterOut)
async def sync_outline_from_content_endpoint(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """根据本章正文重新提炼大纲，人物名以人物表为准。"""
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    try:
        await sync_chapter_outline_from_content(db, chapter_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"根据正文同步大纲失败：{e}") from e
    await db.refresh(ch)
    return _chapter_out(ch)


@router.post("/chapters/{chapter_id}/title/generate", response_model=ChapterTitleGenerateOut)
async def generate_chapter_title_endpoint(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """根据本章正文生成章标题（正文确定后使用）。"""
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    content = html_to_plain(ch.content or "")
    if not content.strip():
        raise HTTPException(status_code=400, detail="请先撰写或生成章节正文")
    book_r = await db.execute(select(Book).where(Book.id == ch.book_id))
    book = book_r.scalar_one_or_none()
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    router = get_model_router()
    try:
        title = await generate_chapter_title_from_content(
            router,
            book,
            content,
            title_style_hint=_title_style_hint(book.genre or ""),
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"标题生成失败：{e}") from e
    ch.title = title
    await db.flush()
    await db.refresh(ch)
    return ChapterTitleGenerateOut(title=title)


@router.post("/chapters/{chapter_id}/diagnosis/run", response_model=DiagnosisReportOut)
async def diagnosis_run(
    chapter_id: uuid.UUID,
    slow_brake: bool = Query(False, description="减速模式：放宽推进类规则"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    text = (ch.content or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="章节正文为空，无法诊断")
    svc = ChapterDiagnosisService(db)
    try:
        issues, metrics, summary = await svc.run_and_persist(
            ch, ch.book_id, chapter_id, text, slow_brake=slow_brake
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"章节诊断失败：{e}") from e
    snap = (ch.generation_meta or {}).get("diagnosis_snapshot") if isinstance(ch.generation_meta, dict) else {}
    insights = (
        [DiagnosisInsight.model_validate(i) for i in snap.get("insights", [])]
        if isinstance(snap, dict)
        else []
    )
    return svc.to_report(
        chapter_id,
        issues,
        metrics,
        summary,
        content=ch.content,
        insights=insights,
        rule_pack_id=str(snap.get("rule_pack_id", "")) if isinstance(snap, dict) else "",
        rule_pack_label=str(snap.get("rule_pack_label", "")) if isinstance(snap, dict) else "",
    )


@router.get("/chapters/{chapter_id}/diagnosis/latest", response_model=DiagnosisReportOut)
async def diagnosis_latest(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    issues = issues_from_meta(ch.generation_meta)
    snap = (ch.generation_meta or {}).get("diagnosis_snapshot") if isinstance(ch.generation_meta, dict) else None
    metrics_data = snap.get("metrics") if isinstance(snap, dict) else (ch.generation_meta or {}).get("pace_metrics")
    from webnovel_shared.schemas import DiagnosisMetrics

    metrics = DiagnosisMetrics.model_validate(metrics_data or {})
    summary = str(snap.get("summary") or "") if isinstance(snap, dict) else ""
    score = float(snap.get("score", metrics.rule_score)) if isinstance(snap, dict) else metrics.rule_score
    insights = (
        [DiagnosisInsight.model_validate(i) for i in snap.get("insights", [])]
        if isinstance(snap, dict)
        else []
    )
    return DiagnosisReportOut(
        chapter_id=chapter_id,
        issues=issues,
        metrics=metrics,
        insights=insights,
        score=score,
        passed=not any(i.severity == "error" for i in issues),
        has_blocking=any(i.severity == "error" for i in issues),
        summary=summary or ("暂无诊断记录" if not issues else ""),
        content=ch.content,
        rule_pack_id=str(snap.get("rule_pack_id", "")) if isinstance(snap, dict) else "",
        rule_pack_label=str(snap.get("rule_pack_label", "")) if isinstance(snap, dict) else "",
    )


@router.post("/chapters/{chapter_id}/diagnosis/fix", response_model=DiagnosisReportOut)
async def diagnosis_fix(
    chapter_id: uuid.UUID,
    body: DiagnosisFixRequest | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    text = (ch.content or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="章节正文为空，无法修复")
    svc = ChapterDiagnosisService(db)
    req = body or DiagnosisFixRequest()
    try:
        final, issues, metrics, auto_fixed, attempts = await svc.fix_and_persist(
            ch,
            ch.book_id,
            chapter_id,
            text,
            auto_apply=req.auto_apply,
            request=req,
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"章节修复失败：{e}") from e
    summary = ""
    snap = (ch.generation_meta or {}).get("diagnosis_snapshot")
    if isinstance(snap, dict):
        summary = str(snap.get("summary") or "")
    insights = []
    if isinstance(snap, dict) and snap.get("insights"):
        insights = [DiagnosisInsight.model_validate(i) for i in snap["insights"]]
    return svc.to_report(
        chapter_id,
        issues,
        metrics,
        summary,
        auto_fixed=auto_fixed,
        repair_attempts=attempts,
        content=final if req.auto_apply else None,
        insights=insights,
        rule_pack_id=str(snap.get("rule_pack_id", "")) if isinstance(snap, dict) else "",
        rule_pack_label=str(snap.get("rule_pack_label", "")) if isinstance(snap, dict) else "",
    )


@router.post("/chapters/{chapter_id}/diagnosis/fix-preview", response_model=DiagnosisFixPreviewOut)
async def diagnosis_fix_preview(
    chapter_id: uuid.UUID,
    body: DiagnosisFixPreviewRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    text = (ch.content or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="章节正文为空")
    svc = ChapterDiagnosisService(db)
    try:
        return await svc.preview_local_fix(ch, ch.book_id, chapter_id, body.issue_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"局部修复预览失败：{e}") from e


@router.post("/chapters/{chapter_id}/diagnosis/fix-apply", response_model=DiagnosisReportOut)
async def diagnosis_fix_apply(
    chapter_id: uuid.UUID,
    body: DiagnosisFixApplyRequest,
    slow_brake: bool = Query(False),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    svc = ChapterDiagnosisService(db)
    try:
        _, report = await svc.apply_local_fix(
            ch, ch.book_id, chapter_id, body, slow_brake=slow_brake
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"局部修复应用失败：{e}") from e
    return report


@router.post("/chapters/{chapter_id}/consistency-check", response_model=ConsistencyReportOut)
async def consistency_check(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """已合并至章节诊断；保留兼容，返回语义类问题子集。"""
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    text = (ch.content or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="章节正文为空，无法校验")
    svc = ChapterDiagnosisService(db)
    try:
        issues, _, _ = await svc.run_and_persist(ch, ch.book_id, chapter_id, text)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"连贯性校验失败：{e}") from e
    legacy = [diagnosis_to_consistency(i) for i in issues if i.rule_id.startswith("consistency.")]
    return ConsistencyReportOut(
        chapter_id=chapter_id,
        issues=legacy,
        has_blocking=any(i.severity == "block" for i in legacy),
        content=ch.content,
    )


@router.post("/chapters/{chapter_id}/consistency-fix", response_model=ConsistencyReportOut)
async def consistency_fix(
    chapter_id: uuid.UUID,
    auto_apply: bool = Query(True, description="将修订写回章节"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """已合并至章节诊断修复；保留兼容。"""
    report = await diagnosis_fix(
        chapter_id,
        DiagnosisFixRequest(severity_filter="all", auto_apply=auto_apply),
        user,
        db,
    )
    legacy = [diagnosis_to_consistency(i) for i in report.issues if i.rule_id.startswith("consistency.")]
    return ConsistencyReportOut(
        chapter_id=chapter_id,
        issues=legacy,
        has_blocking=report.has_blocking,
        auto_fixed=report.auto_fixed,
        content=report.content,
    )


@router.post("/chapters/{chapter_id}/pace-check", response_model=PaceReportOut)
async def pace_check(
    chapter_id: uuid.UUID,
    slow_brake: bool = Query(False),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """已合并至章节诊断；保留兼容，返回结构/节奏类问题子集。"""
    report = await diagnosis_run(chapter_id, slow_brake=slow_brake, user=user, db=db)
    from webnovel_shared.schemas import PaceMetrics

    pace_issues = [diagnosis_to_pace(i) for i in report.issues if i.rule_id.startswith("pace.")]
    metrics = PaceMetrics(
        word_count=report.metrics.word_count,
        conflict_hits=report.metrics.conflict_hits,
        hook_hits=report.metrics.hook_hits,
        shuangdian_hits=report.metrics.shuangdian_hits,
        dialogue_ratio=report.metrics.dialogue_ratio,
        environment_ratio=report.metrics.environment_ratio,
        inner_monologue_ratio=report.metrics.inner_monologue_ratio,
        longest_flat_segment=report.metrics.longest_flat_segment,
        rule_score=report.metrics.rule_score,
    )
    return PaceReportOut(
        chapter_id=chapter_id,
        issues=pace_issues,
        metrics=metrics,
        passed=report.passed,
        has_blocking=report.has_blocking,
        content=report.content,
    )


@router.post("/chapters/{chapter_id}/pace-fix", response_model=PaceReportOut)
async def pace_fix(
    chapter_id: uuid.UUID,
    auto_apply: bool = Query(True, description="将节奏修订写回章节"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """已合并至章节诊断修复；保留兼容。"""
    report = await diagnosis_fix(
        chapter_id,
        DiagnosisFixRequest(severity_filter="error", auto_apply=auto_apply),
        user,
        db,
    )
    from webnovel_shared.schemas import PaceMetrics

    pace_issues = [diagnosis_to_pace(i) for i in report.issues if i.rule_id.startswith("pace.")]
    metrics = PaceMetrics(
        word_count=report.metrics.word_count,
        conflict_hits=report.metrics.conflict_hits,
        hook_hits=report.metrics.hook_hits,
        shuangdian_hits=report.metrics.shuangdian_hits,
        dialogue_ratio=report.metrics.dialogue_ratio,
        environment_ratio=report.metrics.environment_ratio,
        inner_monologue_ratio=report.metrics.inner_monologue_ratio,
        longest_flat_segment=report.metrics.longest_flat_segment,
        rule_score=report.metrics.rule_score,
    )
    return PaceReportOut(
        chapter_id=chapter_id,
        issues=pace_issues,
        metrics=metrics,
        passed=report.passed,
        has_blocking=report.has_blocking,
        auto_fixed=report.auto_fixed,
        repair_attempts=report.repair_attempts,
        content=report.content,
    )


@router.post("/chapters/{chapter_id}/generate")
async def generate_chapter(
    chapter_id: uuid.UUID,
    body: ChapterGenerateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_chapter_owned(db, chapter_id, user.id)
    svc = GenerationService(db)
    settings = get_settings()

    if body.stream:

        async def event_generator():
            buffer = ""
            try:
                async for token in svc.generate_stream(chapter_id, body):
                    buffer += token
                    yield {"event": "token", "data": json.dumps({"token": token})}
                result = await svc.complete_from_stream_buffer(chapter_id, body, buffer)
                yield {"event": "done", "data": result.model_dump_json()}
            except Exception as e:
                logger.exception("stream generate failed chapter_id=%s", chapter_id)
                await db.rollback()
                if not settings.stream_fallback_enabled:
                    yield {
                        "event": "error",
                        "data": json.dumps(
                            {"message": str(e), "partial": buffer[:500]},
                            ensure_ascii=False,
                        ),
                    }
                    return
                try:
                    async with async_session_factory() as fallback_db:
                        fallback_svc = GenerationService(fallback_db)
                        fallback = await fallback_svc.generate(
                            chapter_id, ChapterGenerateRequest(**{**body.model_dump(), "stream": False})
                        )
                        await fallback_db.commit()
                        yield {"event": "done", "data": fallback.model_dump_json()}
                except Exception as e2:
                    logger.exception("fallback generate failed chapter_id=%s", chapter_id)
                    yield {
                        "event": "error",
                        "data": json.dumps({"message": str(e2), "partial": buffer[:500]}, ensure_ascii=False),
                    }

        return EventSourceResponse(event_generator())

    try:
        return await svc.generate(chapter_id, body)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except NarrativeGateBlockedError as e:
        raise HTTPException(
            status_code=409,
            detail={
                "type": "narrative_gate_blocked",
                "message": str(e),
                "issues": e.issues,
                "repair_hints": e.repair_hints,
                "repair_attempts": e.repair_attempts,
            },
        ) from e
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
    except ValidationError as e:
        raise HTTPException(
            status_code=422,
            detail="模型返回的数据格式有误，请重试生成",
        ) from e
    except Exception as e:
        logger.exception("chapter generate failed chapter_id=%s", chapter_id)
        msg = str(e)
        if "模板 " in msg and "渲染失败" in msg:
            detail = msg
        else:
            detail = f"章节生成失败：{msg}"
        raise HTTPException(status_code=502, detail=detail) from e


@router.post("/chapters/{chapter_id}/regenerate")
async def regenerate_chapter(
    chapter_id: uuid.UUID,
    body: ChapterRegenerateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """根据作者意见对已有正文重新生成或定向修正。"""
    await _get_chapter_owned(db, chapter_id, user.id)
    svc = GenerationService(db)
    settings = get_settings()

    if body.stream:

        async def event_generator():
            buffer = ""
            try:
                async for token in svc.regenerate_stream(chapter_id, body):
                    buffer += token
                    yield {"event": "token", "data": json.dumps({"token": token})}
                result = await svc.complete_regenerate_from_stream_buffer(chapter_id, body, buffer)
                yield {"event": "done", "data": result.model_dump_json()}
            except Exception as e:
                logger.exception("stream regenerate failed chapter_id=%s", chapter_id)
                await db.rollback()
                if not settings.stream_fallback_enabled:
                    yield {
                        "event": "error",
                        "data": json.dumps(
                            {"message": str(e), "partial": buffer[:500]},
                            ensure_ascii=False,
                        ),
                    }
                    return
                try:
                    async with async_session_factory() as fallback_db:
                        fallback_svc = GenerationService(fallback_db)
                        fallback = await fallback_svc.regenerate(
                            chapter_id,
                            ChapterRegenerateRequest(**{**body.model_dump(), "stream": False}),
                        )
                        await fallback_db.commit()
                        yield {"event": "done", "data": fallback.model_dump_json()}
                except Exception as e2:
                    logger.exception("fallback regenerate failed chapter_id=%s", chapter_id)
                    yield {
                        "event": "error",
                        "data": json.dumps({"message": str(e2), "partial": buffer[:500]}, ensure_ascii=False),
                    }

        return EventSourceResponse(event_generator())

    try:
        return await svc.regenerate(chapter_id, body)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except NarrativeGateBlockedError as e:
        raise HTTPException(
            status_code=409,
            detail={
                "type": "narrative_gate_blocked",
                "message": str(e),
                "issues": e.issues,
                "repair_hints": e.repair_hints,
                "repair_attempts": e.repair_attempts,
            },
        ) from e
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
    except ValidationError as e:
        raise HTTPException(
            status_code=422,
            detail="模型返回的数据格式有误，请重试",
        ) from e


@router.get("/chapters/{chapter_id}/memory-context", response_model=MemoryContextOut)
async def memory_context(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    mem = MemoryService(db)
    return await mem.build_context(ch.book_id, chapter_id)


@router.post("/chapters/{chapter_id}/polish", response_model=PolishResult)
async def polish_chapter(
    chapter_id: uuid.UUID,
    body: PolishRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_chapter_owned(db, chapter_id, user.id)
    svc = PolishService(db)
    return await svc.polish(body)


@router.post("/chapters/{chapter_id}/peer-review", response_model=PeerReviewReport)
async def chapter_peer_review(
    chapter_id: uuid.UUID,
    body: ChapterPeerReviewRequest | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """多 AI 连续性联合评审本章：结合前文与长期设定，各评审模型独立分析（主创作模型不参与）。"""
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    try:
        return await review_chapter(db, ch, content=body.content if body else None)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"连续性联合评审失败：{e}") from e


@router.post(
    "/chapters/{chapter_id}/peer-review/synthesize",
    response_model=CreatorInterpretationOut,
)
async def chapter_peer_review_synthesize(
    chapter_id: uuid.UUID,
    body: PeerReviewSynthesizeRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """主创作模型理解各评审意见，生成可编辑的主创理解。"""
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    try:
        return await synthesize_creator_interpretation(
            db,
            ch,
            body.report,
            content=body.content,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"主创理解生成失败：{e}") from e


@router.get("/chapters/{chapter_id}/quality-report", response_model=QualityReport)
async def quality_report(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    evaluator = QualityEvaluator()
    return await evaluator.llm_evaluate(ch.content or "（空）", chapter_id=chapter_id)


@router.get("/chapters/{chapter_id}/analytics", response_model=ChapterAnalytics)
async def analytics(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    svc = PolishService(db)
    return await svc.analytics(chapter_id, ch.content or "")


@router.get("/chapters/{chapter_id}/generation-runs/latest", response_model=GenerationRunOut)
async def latest_generation_run(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_chapter_owned(db, chapter_id, user.id)
    result = await db.execute(
        select(GenerationRun)
        .where(GenerationRun.chapter_id == chapter_id)
        .order_by(GenerationRun.created_at.desc())
        .limit(1)
    )
    run = result.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="No generation run found")
    return _generation_run_out(run)


@router.get("/chapters/{chapter_id}/generation-runs/{run_id}", response_model=GenerationRunOut)
async def get_generation_run(
    chapter_id: uuid.UUID,
    run_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_chapter_owned(db, chapter_id, user.id)
    result = await db.execute(
        select(GenerationRun).where(
            GenerationRun.id == run_id,
            GenerationRun.chapter_id == chapter_id,
        )
    )
    run = result.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Generation run not found")
    return _generation_run_out(run)


async def _assert_book(db: AsyncSession, book_id: uuid.UUID, user_id: uuid.UUID) -> None:
    role_result = await db.execute(select(User.role).where(User.id == user_id))
    query = select(Book).where(Book.id == book_id)
    if role_result.scalar_one_or_none() != "admin":
        query = query.where(Book.user_id == user_id)
    result = await db.execute(query)
    if not result.scalar_one_or_none():
        raise HTTPException(404, "Book not found")


async def _get_chapter_owned(db: AsyncSession, chapter_id: uuid.UUID, user_id: uuid.UUID) -> Chapter:
    role_result = await db.execute(select(User.role).where(User.id == user_id))
    query = select(Chapter).join(Book).where(Chapter.id == chapter_id)
    if role_result.scalar_one_or_none() != "admin":
        query = query.where(Book.user_id == user_id)
    result = await db.execute(query)
    ch = result.scalar_one_or_none()
    if not ch:
        raise HTTPException(404, "Chapter not found")
    return ch


def _generation_run_out(run: GenerationRun) -> GenerationRunOut:
    return GenerationRunOut(
        id=run.id,
        chapter_id=run.chapter_id,
        status=run.status,
        scene_plan_id=run.scene_plan_id,
        beat_plan_id=run.beat_plan_id,
        retrieved_memory_ids=[str(x) for x in (run.retrieved_memory_ids or [])],
        injected_foreshadowing=list(run.injected_foreshadowing or []),
        prompt_hash=run.prompt_hash or "",
        model_id=run.model_id or "",
        token_usage=run.token_usage or {},
        created_at=run.created_at,
    )


def _chapter_out(ch: Chapter, *, omit_content: bool = False) -> ChapterOut:
    raw_content = ch.content or ""
    has_content = bool(raw_content.strip())
    return ChapterOut(
        id=ch.id,
        book_id=ch.book_id,
        volume_id=ch.volume_id,
        order_index=ch.order_index,
        title=ch.title,
        content="" if omit_content else raw_content,
        has_content=has_content,
        outline_snapshot=ch.outline_snapshot or {},
        generation_meta=ch.generation_meta or {},
        status=ch.status,
        summary=ch.summary or "",
    )
