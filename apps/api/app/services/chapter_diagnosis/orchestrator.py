"""Unified AI chapter diagnosis: consistency + rule engine in one pipeline."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Book, Chapter
from app.services.consistency import ConsistencyService, _should_auto_fix
from app.services.generation_state import merge_generation_meta, now_iso
from app.services.novel_rule_engine import (
    RULE_ENGINE_VERSION,
    build_chapter_card,
    get_novel_config,
)
from app.services.pace_engine import evaluate_pace_with_metrics, has_blocking_issue
from app.services.pace_service import PaceService
from app.services.router_factory import get_model_router
from app.rules.catalog import ActiveRuleContext, get_genre_pack_catalog
from app.services.chapter_diagnosis.fix_local import LocalFixService
from app.services.chapter_diagnosis.plugins.base import PluginContext
from app.services.chapter_diagnosis.plugins.runner import enrich_metrics_with_insights, run_diagnosis_plugins
from app.services.chapter_diagnosis.issue_utils import (
    DIAGNOSIS_VERSION,
    build_summary,
    compute_health_score,
    consistency_to_diagnosis,
    has_blocking,
    issue_stable_id,
    merge_issues,
    pace_metrics_to_diagnosis,
    pace_to_diagnosis,
    snapshot_from_run,
    split_legacy_issues,
    content_hash,
)
from webnovel_model_router import ModelRouter
from webnovel_shared.schemas import (
    ConsistencyIssue,
    DiagnosisFixApplyRequest,
    DiagnosisFixPreviewOut,
    DiagnosisFixRequest,
    DiagnosisIssue,
    DiagnosisInsight,
    DiagnosisMetrics,
    DiagnosisReportOut,
    DiagnosisSnapshotMeta,
    PaceIssue,
    PaceMetrics,
    RulePackOut,
)

__all__ = ["ChapterDiagnosisService", "DIAGNOSIS_VERSION"]


class ChapterDiagnosisService:
    def __init__(self, db: AsyncSession, router: ModelRouter | None = None):
        self.db = db
        self.router = router or get_model_router()
        self.consistency = ConsistencyService(db, self.router)
        self.pace = PaceService(db, self.router)
        self.local_fix = LocalFixService(db, self.router)
        self.pack_catalog = get_genre_pack_catalog()

    async def run(
        self,
        book_id: uuid.UUID,
        chapter_id: uuid.UUID,
        chapter_text: str,
        *,
        slow_brake: bool = False,
    ) -> tuple[list[DiagnosisIssue], DiagnosisMetrics, str, list[DiagnosisInsight], ActiveRuleContext]:
        if not (chapter_text or "").strip():
            empty = DiagnosisIssue(
                id=issue_stable_id("pace.empty_content", "章节正文为空"),
                rule_id="pace.empty_content",
                dimension="plot",
                severity="error",
                category="empty_content",
                message="章节正文为空",
                suggestion="请先撰写或生成本章正文",
                source="deterministic",
                priority=5,
            )
            metrics = DiagnosisMetrics()
            return [empty], metrics, build_summary([empty], 0.0), [], self._empty_pack_ctx()

        book, chapter = await self._load_book_chapter(book_id, chapter_id)
        rule_ctx = self.pack_catalog.resolve(book)
        config = get_novel_config(book)
        card = build_chapter_card(book, chapter, chapter.outline_snapshot or {}, config=config)
        outline = chapter.outline_snapshot or {}

        pace_issues, pace_metrics = evaluate_pace_with_metrics(
            chapter_text,
            config=config,
            chapter_card=card,
            slow_brake=slow_brake,
        )
        deterministic = [pace_to_diagnosis(i) for i in pace_issues]
        metrics = pace_metrics_to_diagnosis(pace_metrics)

        semantic: list[DiagnosisIssue] = []
        try:
            consistency_issues = await self.consistency.check(book_id, chapter_id, chapter_text)
            semantic = [consistency_to_diagnosis(i) for i in consistency_issues]
        except Exception:
            semantic = []

        issues = merge_issues(deterministic, semantic)
        plugin_ctx = PluginContext(
            chapter_text=chapter_text,
            outline_emotion_curve=list(outline.get("emotion_curve") or []),
            chapter_card=card,
            config=config,
            pack_weights=rule_ctx.weights,
            order_index=chapter.order_index,
        )
        insights, _ = run_diagnosis_plugins(plugin_ctx)
        metrics = enrich_metrics_with_insights(metrics, insights)
        summary = build_summary(issues, compute_health_score(issues))
        return issues, metrics, summary, insights, rule_ctx

    async def run_and_persist(
        self,
        chapter: Chapter,
        book_id: uuid.UUID,
        chapter_id: uuid.UUID,
        chapter_text: str,
        *,
        slow_brake: bool = False,
        auto_fixed: bool | None = None,
        repair_attempts: int | None = None,
    ) -> tuple[list[DiagnosisIssue], DiagnosisMetrics, str]:
        issues, metrics, summary, insights, rule_ctx = await self.run(
            book_id, chapter_id, chapter_text, slow_brake=slow_brake
        )
        checked_at = now_iso()
        snap = snapshot_from_run(
            issues,
            metrics,
            text=chapter_text,
            checked_at=checked_at,
            auto_fixed=bool(auto_fixed),
            repair_attempts=repair_attempts or 0,
            insights=insights,
            rule_pack_id=rule_ctx.pack_id,
            rule_pack_label=rule_ctx.pack_label,
            rule_pack_ids=rule_ctx.pack_ids,
        )
        self._apply_meta(chapter, snap, issues, metrics)
        return issues, metrics, summary

    def rule_pack_for_book(self, book: Book) -> RulePackOut:
        ctx = self.pack_catalog.resolve(book)
        return RulePackOut(
            pack_id=ctx.pack_id,
            pack_label=ctx.pack_label,
            pack_ids=ctx.pack_ids,
            weights=ctx.weights,
            rules_version=ctx.rules_version,
        )

    async def preview_local_fix(
        self,
        chapter: Chapter,
        book_id: uuid.UUID,
        chapter_id: uuid.UUID,
        issue_id: str,
    ) -> DiagnosisFixPreviewOut:
        from app.services.chapter_diagnosis.issue_utils import issues_from_meta

        text = (chapter.content or "").strip()
        issues = issues_from_meta(chapter.generation_meta)
        issue = next((i for i in issues if i.id == issue_id), None)
        if not issue:
            issues, _, _, _, _ = await self.run(book_id, chapter_id, text)
            issue = next((i for i in issues if i.id == issue_id), None)
        if not issue:
            raise ValueError("未找到对应诊断项")
        return await self.local_fix.preview(book_id, chapter_id, text, issue)

    async def apply_local_fix(
        self,
        chapter: Chapter,
        book_id: uuid.UUID,
        chapter_id: uuid.UUID,
        body: DiagnosisFixApplyRequest,
        *,
        slow_brake: bool = False,
    ) -> tuple[str, DiagnosisReportOut]:
        from app.services.chapter_diagnosis.issue_utils import issues_from_meta

        text = (chapter.content or "").strip()
        issues = issues_from_meta(chapter.generation_meta)
        issue = next((i for i in issues if i.id == body.issue_id), None)
        if not issue:
            raise ValueError("未找到对应诊断项")
        if body.chapter_after:
            chapter.content = body.chapter_after
            final = body.chapter_after
        else:
            preview = await self.local_fix.preview(book_id, chapter_id, text, issue)
            final = await self.local_fix.apply_preview(chapter, preview)
        issues, metrics, summary = await self.run_and_persist(
            chapter, book_id, chapter_id, final, slow_brake=slow_brake
        )
        snap = (chapter.generation_meta or {}).get("diagnosis_snapshot", {})
        insights = []
        if isinstance(snap, dict) and snap.get("insights"):
            insights = [DiagnosisInsight.model_validate(i) for i in snap["insights"]]
        report = self.to_report(
            chapter_id,
            issues,
            metrics,
            summary,
            content=final,
            insights=insights,
            rule_pack_id=str(snap.get("rule_pack_id", "")) if isinstance(snap, dict) else "",
            rule_pack_label=str(snap.get("rule_pack_label", "")) if isinstance(snap, dict) else "",
        )
        return final, report

    async def fix(
        self,
        book_id: uuid.UUID,
        chapter_id: uuid.UUID,
        chapter_text: str,
        issues: list[DiagnosisIssue],
        metrics: DiagnosisMetrics,
        *,
        request: DiagnosisFixRequest | None = None,
    ) -> str:
        if not issues or not (chapter_text or "").strip():
            return chapter_text

        req = request or DiagnosisFixRequest()
        selected = self._select_fixable(issues, req)
        if not selected:
            return chapter_text

        pace_legacy = [
            PaceIssue.model_validate(i.model_dump())
            for i in selected
            if i.source == "deterministic" or i.rule_id.startswith("pace.")
        ]
        consistency_legacy = [
            ConsistencyIssue.model_validate(
                {
                    "severity": "block" if i.severity == "error" else "warn",
                    "category": i.category,
                    "message": i.message,
                    "span_hint": i.span_hint,
                }
            )
            for i in selected
            if i.source == "llm" or i.rule_id.startswith("consistency.")
        ]

        text = chapter_text
        if pace_legacy:
            pace_m = PaceMetrics(
                word_count=metrics.word_count,
                dialogue_ratio=metrics.dialogue_ratio,
                environment_ratio=metrics.environment_ratio,
                inner_monologue_ratio=metrics.inner_monologue_ratio,
                conflict_hits=metrics.conflict_hits,
                hook_hits=metrics.hook_hits,
                shuangdian_hits=metrics.shuangdian_hits,
                longest_flat_segment=metrics.longest_flat_segment,
                rule_score=metrics.rule_score,
            )
            text = await self.pace.fix(book_id, chapter_id, text, pace_legacy, pace_m)
        if consistency_legacy:
            text = await self.consistency.fix(book_id, chapter_id, text, consistency_legacy)
        return text

    async def fix_and_persist(
        self,
        chapter: Chapter,
        book_id: uuid.UUID,
        chapter_id: uuid.UUID,
        chapter_text: str,
        *,
        slow_brake: bool = False,
        auto_apply: bool = True,
        request: DiagnosisFixRequest | None = None,
        max_attempts: int = 1,
    ) -> tuple[str, list[DiagnosisIssue], DiagnosisMetrics, bool, int]:
        issues, metrics, _ = await self.run_and_persist(
            chapter, book_id, chapter_id, chapter_text, slow_brake=slow_brake
        )
        text = chapter_text
        attempts = 0
        auto_fixed = False
        req = request or DiagnosisFixRequest(auto_apply=auto_apply)

        while attempts < max_attempts and self._should_auto_fix(issues, req):
            attempts += 1
            fixed = await self.fix(book_id, chapter_id, text, issues, metrics, request=req)
            if fixed == text:
                break
            auto_fixed = True
            text = fixed
            if auto_apply:
                chapter.content = fixed
            issues, metrics, _ = await self.run_and_persist(
                chapter,
                book_id,
                chapter_id,
                text,
                slow_brake=slow_brake,
                auto_fixed=True,
                repair_attempts=attempts,
            )

        if not auto_fixed:
            chapter.generation_meta = merge_generation_meta(
                chapter.generation_meta,
                pace_repair_attempts=attempts,
            )
        return text, issues, metrics, auto_fixed, attempts

    async def check_fix_and_persist(
        self,
        chapter: Chapter,
        book_id: uuid.UUID,
        chapter_id: uuid.UUID,
        chapter_text: str,
        *,
        slow_brake: bool = False,
        auto_fix_blocking: bool = True,
    ) -> tuple[str, list[DiagnosisIssue], DiagnosisMetrics, bool, int]:
        req = DiagnosisFixRequest(auto_apply=True, severity_filter="error")
        if not auto_fix_blocking:
            issues, metrics, _ = await self.run_and_persist(
                chapter, book_id, chapter_id, chapter_text, slow_brake=slow_brake
            )
            return chapter_text, issues, metrics, False, 0
        return await self.fix_and_persist(
            chapter,
            book_id,
            chapter_id,
            chapter_text,
            slow_brake=slow_brake,
            auto_apply=True,
            request=req,
            max_attempts=1,
        )

    def to_report(
        self,
        chapter_id: uuid.UUID,
        issues: list[DiagnosisIssue],
        metrics: DiagnosisMetrics,
        summary: str,
        *,
        auto_fixed: bool = False,
        repair_attempts: int = 0,
        content: str | None = None,
        insights: list[DiagnosisInsight] | None = None,
        rule_pack_id: str = "",
        rule_pack_label: str = "",
    ) -> DiagnosisReportOut:
        score = compute_health_score(issues)
        passed = not has_blocking(issues)
        return DiagnosisReportOut(
            chapter_id=chapter_id,
            issues=issues,
            metrics=metrics,
            insights=list(insights or []),
            score=score,
            passed=passed,
            has_blocking=not passed,
            summary=summary,
            version=DIAGNOSIS_VERSION,
            auto_fixed=auto_fixed,
            repair_attempts=repair_attempts,
            content=content,
            rule_pack_id=rule_pack_id,
            rule_pack_label=rule_pack_label,
        )

    @staticmethod
    def _empty_pack_ctx() -> ActiveRuleContext:
        return ActiveRuleContext(
            pack_id="base_webnovel",
            pack_label="通用网文",
            pack_ids=["base_webnovel"],
            weights={},
        )

    def _select_fixable(
        self, issues: list[DiagnosisIssue], req: DiagnosisFixRequest
    ) -> list[DiagnosisIssue]:
        if req.issue_ids:
            ids = set(req.issue_ids)
            return [i for i in issues if i.id in ids and i.fixable]
        filt = (req.severity_filter or "error").lower()
        if filt == "all":
            return [i for i in issues if i.fixable]
        if filt == "warning":
            return [i for i in issues if i.fixable and i.severity in ("error", "warning")]
        return [i for i in issues if i.fixable and i.severity == "error"]

    def _should_auto_fix(self, issues: list[DiagnosisIssue], req: DiagnosisFixRequest) -> bool:
        selected = self._select_fixable(issues, req)
        if not selected:
            return False
        if any(i.severity == "error" for i in selected):
            return True
        legacy = [
            ConsistencyIssue(
                severity="block" if i.severity == "error" else "warn",
                category=i.category,
                message=i.message,
                span_hint=i.span_hint,
            )
            for i in selected
            if i.rule_id.startswith("consistency.")
        ]
        if legacy and _should_auto_fix(legacy):
            return True
        pace_legacy = [
            PaceIssue(
                severity="block" if i.severity == "error" else "warn",
                category=i.category,
                message=i.message,
                suggestion=i.suggestion,
                span_hint=i.span_hint,
            )
            for i in selected
            if i.rule_id.startswith("pace.")
        ]
        return bool(pace_legacy) and has_blocking_issue(pace_legacy)

    def _apply_meta(
        self,
        chapter: Chapter,
        snap: DiagnosisSnapshotMeta,
        issues: list[DiagnosisIssue],
        metrics: DiagnosisMetrics,
    ) -> None:
        consistency_raw, pace_raw = split_legacy_issues(issues)
        checked_at = snap.checked_at or now_iso()
        chapter.generation_meta = merge_generation_meta(
            chapter.generation_meta,
            consistency_issues=consistency_raw,
            consistency_checked_at=checked_at,
            pace_issues=pace_raw,
            pace_metrics={
                "word_count": metrics.word_count,
                "action_hits": 0,
                "conflict_hits": metrics.conflict_hits,
                "hook_hits": metrics.hook_hits,
                "shuangdian_hits": metrics.shuangdian_hits,
                "dialogue_ratio": metrics.dialogue_ratio,
                "environment_ratio": metrics.environment_ratio,
                "inner_monologue_ratio": metrics.inner_monologue_ratio,
                "longest_flat_segment": metrics.longest_flat_segment,
                "rule_score": metrics.rule_score,
            },
            pace_passed=snap.passed,
            pace_checked_at=checked_at,
            rule_engine_version=RULE_ENGINE_VERSION,
            diagnosis_snapshot=snap,
            diagnosis_auto_fixed=snap.auto_fixed,
        )

    async def _load_book_chapter(
        self, book_id: uuid.UUID, chapter_id: uuid.UUID
    ) -> tuple[Book, Chapter]:
        book_r = await self.db.execute(select(Book).where(Book.id == book_id))
        book = book_r.scalar_one()
        chapter_r = await self.db.execute(select(Chapter).where(Chapter.id == chapter_id))
        chapter = chapter_r.scalar_one()
        return book, chapter
