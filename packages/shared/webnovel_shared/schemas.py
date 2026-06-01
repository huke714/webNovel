from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from webnovel_shared.constants import FeedbackRating, PolishLevel


# --- Books ---
class GenreItem(BaseModel):
    label: str
    description: str


class GenreCatalogOut(BaseModel):
    genres: list[GenreItem]


class GenreSuggestRequest(BaseModel):
    logline: str
    title: str = ""


class GenreCandidate(BaseModel):
    genre: str
    reason: str
    confidence: float = 0.0


class GenreSuggestOut(BaseModel):
    recommended: str
    candidates: list[GenreCandidate]


class TitleSuggestRequest(BaseModel):
    logline: str
    genre: str = "玄幻"
    title: str = ""


class TitleCandidate(BaseModel):
    title: str
    reason: str
    confidence: float = 0.0


class TitleSuggestOut(BaseModel):
    recommended: str
    candidates: list[TitleCandidate]


class BookCreate(BaseModel):
    title: str
    genre: str = "玄幻"
    target_words: int = 1_000_000
    logline: str = ""


class BookUpdate(BaseModel):
    title: str | None = None
    genre: str | None = None
    target_words: int | None = None
    logline: str | None = None


class BookOut(BaseModel):
    id: UUID
    title: str
    genre: str
    target_words: int
    logline: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime

    model_config = {"from_attributes": True}


class ReferenceWorkOut(BaseModel):
    title: str
    focus: str = ""
    why_fit: str = ""


class NarrativeLogicOut(BaseModel):
    studied: bool = False
    studied_at: str | None = None
    logic: dict[str, Any] = Field(default_factory=dict)
    reference_works: list[ReferenceWorkOut] = Field(default_factory=list)


# --- Novel rule engine ---
class NovelConfig(BaseModel):
    """Book-level generation rules used to build dynamic prompts."""

    novel_type: str = ""
    platform: str = "番茄"
    pace: str = "fast"
    style: str = "爽文"
    emotion_density: float = Field(0.65, ge=0.0, le=1.0)
    dialogue_ratio: float = Field(0.55, ge=0.0, le=1.0)
    environment_ratio: float = Field(0.08, ge=0.0, le=1.0)
    inner_monologue_ratio: float = Field(0.18, ge=0.0, le=1.0)
    conflict_ratio: float = Field(0.65, ge=0.0, le=1.0)
    hook_density: float = Field(0.85, ge=0.0, le=1.0)
    twist_frequency: int = Field(3, ge=1, le=20)
    chapter_words: int = Field(2500, ge=800, le=8000)
    plot_drive: list[str] = Field(default_factory=list)
    forbidden: list[str] = Field(default_factory=list)
    shuangdian: list[str] = Field(default_factory=list)
    hook_types: list[str] = Field(default_factory=list)
    rhythm_rules: list[str] = Field(default_factory=list)
    version: str = "mvp-1"


class ChapterCard(BaseModel):
    """Per-chapter advancement card derived from outline + NovelConfig."""

    core_event: str = ""
    core_events: list[str] = Field(default_factory=list)
    conflict: str = ""
    shuangdian: str = ""
    gain: str = ""
    hook: str = ""
    forbidden: list[str] = Field(default_factory=list)
    rule_tags: list[str] = Field(default_factory=list)


class PaceIssue(BaseModel):
    severity: str = "warn"  # info | warn | block
    category: str
    message: str
    suggestion: str = ""
    span_hint: str = ""


class PaceMetrics(BaseModel):
    word_count: int = 0
    action_hits: int = 0
    conflict_hits: int = 0
    hook_hits: int = 0
    shuangdian_hits: int = 0
    dialogue_ratio: float = 0.0
    environment_ratio: float = 0.0
    inner_monologue_ratio: float = 0.0
    longest_flat_segment: int = 0
    rule_score: float = 0.0


class PaceReportOut(BaseModel):
    chapter_id: UUID
    issues: list[PaceIssue] = Field(default_factory=list)
    metrics: PaceMetrics = Field(default_factory=PaceMetrics)
    passed: bool = True
    has_blocking: bool = False
    auto_fixed: bool = False
    repair_attempts: int = 0
    content: str | None = None


# --- AI chapter diagnosis (unified consistency + rule engine) ---
class DiagnosisIssue(BaseModel):
    id: str = ""
    rule_id: str = ""
    dimension: str = "plot"  # world | character | timeline | continuity | plot | conflict | payoff | hook | pacing | style | commercial | custom
    severity: str = "warning"  # error | warning | info
    category: str = ""
    message: str = ""
    suggestion: str = ""
    span_hint: str = ""
    source: str = "deterministic"  # deterministic | llm | user
    priority: int = 50
    fixable: bool = True


class DiagnosisMetrics(BaseModel):
    word_count: int = 0
    dialogue_ratio: float = 0.0
    environment_ratio: float = 0.0
    inner_monologue_ratio: float = 0.0
    conflict_hits: int = 0
    hook_hits: int = 0
    shuangdian_hits: int = 0
    longest_flat_segment: int = 0
    rule_score: float = 0.0
    dimension_scores: dict[str, float] = Field(default_factory=dict)


class DiagnosisInsight(BaseModel):
    plugin_id: str
    title: str
    dimension: str = "pacing"
    summary: str = ""
    data: dict[str, Any] = Field(default_factory=dict)


class RulePackOut(BaseModel):
    pack_id: str
    pack_label: str
    pack_ids: list[str] = Field(default_factory=list)
    weights: dict[str, float] = Field(default_factory=dict)
    rules_version: str = ""


class DiagnosisFixPreviewRequest(BaseModel):
    issue_id: str


class DiagnosisFixPreviewOut(BaseModel):
    chapter_id: UUID
    issue_id: str
    rule_id: str = ""
    original_span: str = ""
    proposed_span: str = ""
    change_summary: str = ""
    chapter_before: str = ""
    chapter_after: str = ""
    span_start: int = 0
    span_end: int = 0


class DiagnosisFixApplyRequest(BaseModel):
    issue_id: str
    chapter_after: str | None = None


class DiagnosisSnapshotMeta(BaseModel):
    version: str = "diagnosis-v1"
    issues: list[DiagnosisIssue] = Field(default_factory=list)
    metrics: DiagnosisMetrics = Field(default_factory=DiagnosisMetrics)
    insights: list[DiagnosisInsight] = Field(default_factory=list)
    score: float = 100.0
    passed: bool = True
    has_blocking: bool = False
    checked_at: str | None = None
    content_hash: str = ""
    summary: str = ""
    auto_fixed: bool = False
    repair_attempts: int = 0
    rule_pack_id: str = ""
    rule_pack_label: str = ""
    rule_pack_ids: list[str] = Field(default_factory=list)


class DiagnosisReportOut(BaseModel):
    chapter_id: UUID
    issues: list[DiagnosisIssue] = Field(default_factory=list)
    metrics: DiagnosisMetrics = Field(default_factory=DiagnosisMetrics)
    insights: list[DiagnosisInsight] = Field(default_factory=list)
    score: float = 100.0
    passed: bool = True
    has_blocking: bool = False
    summary: str = ""
    version: str = "diagnosis-v1"
    auto_fixed: bool = False
    repair_attempts: int = 0
    content: str | None = None
    rule_pack_id: str = ""
    rule_pack_label: str = ""


class DiagnosisFixRequest(BaseModel):
    issue_ids: list[str] = Field(default_factory=list)
    severity_filter: str = "error"  # error | warning | all
    auto_apply: bool = True


class BookRuleAnalyticsChapter(BaseModel):
    chapter_id: UUID
    order_index: int
    title: str = ""
    has_content: bool = False
    checked: bool = False
    pace_passed: bool = True
    issue_count: int = 0
    blocking_count: int = 0
    warning_count: int = 0
    rule_engine_version: str = ""


class BookRuleAnalyticsOut(BaseModel):
    book_id: UUID
    chapter_count: int = 0
    generated_count: int = 0
    checked_count: int = 0
    passed_count: int = 0
    pass_rate: float = 0.0
    issue_counts: dict[str, int] = Field(default_factory=dict)
    severity_counts: dict[str, int] = Field(default_factory=dict)
    unchecked_chapters: list[BookRuleAnalyticsChapter] = Field(default_factory=list)
    version_mismatch_chapters: list[BookRuleAnalyticsChapter] = Field(default_factory=list)
    chapters: list[BookRuleAnalyticsChapter] = Field(default_factory=list)


# --- Chapters ---
class ChapterOutlineSnapshot(BaseModel):
    core_events: list[str] = Field(default_factory=list)
    shuangdian_type: str = ""
    emotion_curve: list[str] = Field(default_factory=list)
    foreshadowing_ids: list[str] = Field(default_factory=list)
    target_words: int = 3000
    conflict: str = ""
    gain: str = ""
    hook: str = ""
    forbidden: list[str] = Field(default_factory=list)
    rule_tags: list[str] = Field(default_factory=list)
    chapter_card: ChapterCard = Field(default_factory=ChapterCard)


class ChapterGenerationState(BaseModel):
    phase: str = "idle"  # idle | generating | generated | failed
    run_status: str = ""  # pending | running | retry | completed | failed
    updated_at: str | None = None
    last_error: str = ""


class ChapterGenerationMeta(BaseModel):
    state: ChapterGenerationState = Field(default_factory=ChapterGenerationState)
    model_id: str = ""
    prompt_hash: str = ""
    token_usage: dict[str, Any] = Field(default_factory=dict)
    consistency_issues: list[dict[str, Any]] = Field(default_factory=list)
    consistency_checked_at: str | None = None
    consistency_auto_fixed: bool = False
    pace_issues: list[PaceIssue] = Field(default_factory=list)
    pace_metrics: PaceMetrics = Field(default_factory=PaceMetrics)
    pace_passed: bool = True
    pace_auto_fixed: bool = False
    pace_checked_at: str | None = None
    pace_repair_attempts: int = 0
    rule_engine_version: str = ""
    diagnosis_snapshot: DiagnosisSnapshotMeta | None = None
    diagnosis_auto_fixed: bool = False
    reference_synced_at: str | None = None
    reference_summary_synced: bool = False
    reference_outline_synced: bool = False
    last_regenerate_mode: str = ""
    last_user_feedback: str = ""
    narrative_state_version: str = ""
    narrative_state_mutation: dict[str, Any] = Field(default_factory=dict)
    narrative_state_mutation_hash: str = ""
    narrative_state_mutation_applied: bool = False
    narrative_state_mutation_applied_at: str | None = None
    narrative_state_post_check: dict[str, Any] = Field(default_factory=dict)
    scene_plan_id: str = ""
    beat_plan_id: str = ""
    generation_run_id: str = ""
    nse_repair_attempts: int = 0
    graph_sync_failed: bool = False


class ChapterOut(BaseModel):
    id: UUID
    book_id: UUID
    volume_id: UUID | None
    order_index: int
    title: str
    content: str
    has_content: bool = False
    outline_snapshot: ChapterOutlineSnapshot = Field(default_factory=ChapterOutlineSnapshot)
    generation_meta: ChapterGenerationMeta = Field(default_factory=ChapterGenerationMeta)
    status: str
    summary: str = ""

    model_config = {"from_attributes": True}


class ChapterGenerateRequest(BaseModel):
    """slow_paced：先写正文后定标题（高节奏爽文）；standard：原有大纲驱动生成。"""
    mode: str = "slow_paced"
    temp_guidance: str = ""
    word_count_min: int = 1500
    word_count_max: int = 2000
    slow_brake: bool = Field(False, description="减速模式：几乎不推进剧情，以细节填充")
    title_style: str = Field("", description="章标题风格提示，留空则按类型推断")
    resolve_foreshadowing_ids: list[UUID] = Field(default_factory=list)
    stream: bool = True
    generation_mode: str = Field(
        "standard",
        description="standard | segmented — 分段按场景生成后拼接",
    )


class ChapterTitleGenerateOut(BaseModel):
    title: str


class ChapterReferenceSyncOut(BaseModel):
    summary_updated: bool = False
    outline_synced: bool = False
    message: str = ""


class ChapterUpdateOut(BaseModel):
    chapter: ChapterOut
    reference_sync: ChapterReferenceSyncOut | None = None


class ChapterClearOut(BaseModel):
    """清空章节正文及关联衍生数据后的结果。"""
    chapter: ChapterOut
    stats: dict[str, int] = Field(default_factory=dict)


class ChapterRegenerateRequest(BaseModel):
    """根据作者意见对已有正文重新生成或定向修正。"""
    user_feedback: str = Field(..., min_length=1, max_length=8000)
    mode: str = "revise"  # revise | regenerate
    temp_guidance: str = ""
    word_count_min: int = 2500
    word_count_max: int = 4000
    stream: bool = True
    last_mutation_event_id: UUID | None = Field(
        None,
        description="重生成前已提交的 mutation 事件 ID，用于对齐 runtime 快照",
    )


class ReorderItem(BaseModel):
    chapter_id: UUID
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
    chapter_id: UUID
    order_index: int
    title: str


class BatchDeleteChaptersRequest(BaseModel):
    chapter_ids: list[UUID] = Field(..., min_length=1, max_length=500)


class BatchDeleteChaptersOut(BaseModel):
    deleted: int
    remaining_chapters: int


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
    starter_chapter_id: UUID | None = None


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


class NewForeshadowing(BaseModel):
    desc: str
    importance: str = "medium"


class CharacterStateUpdate(BaseModel):
    character_id: UUID
    changes: dict[str, Any] = Field(default_factory=dict)


class ConsistencyIssue(BaseModel):
    severity: str  # warn | block
    category: str
    message: str
    span_hint: str = ""


class ChapterGenerateResult(BaseModel):
    title: str
    content: str
    summary: str
    new_foreshadowing: list[NewForeshadowing] = Field(default_factory=list)
    resolved_foreshadowing_ids: list[str] = Field(default_factory=list)
    character_state_updates: list[CharacterStateUpdate] = Field(default_factory=list)
    emotion_curve_actual: list[str] = Field(default_factory=list)
    consistency_issues: list[ConsistencyIssue] = Field(default_factory=list)
    consistency_auto_fixed: bool = False
    pace_issues: list[PaceIssue] = Field(default_factory=list)
    pace_metrics: PaceMetrics = Field(default_factory=PaceMetrics)
    pace_passed: bool = True
    pace_auto_fixed: bool = False
    pace_repair_attempts: int = 0
    diagnosis_issues: list[DiagnosisIssue] = Field(default_factory=list)
    diagnosis_metrics: DiagnosisMetrics = Field(default_factory=DiagnosisMetrics)
    diagnosis_score: float = 100.0
    diagnosis_passed: bool = True
    diagnosis_auto_fixed: bool = False
    diagnosis_repair_attempts: int = 0


class ConsistencyReportOut(BaseModel):
    chapter_id: UUID
    issues: list[ConsistencyIssue] = Field(default_factory=list)
    has_blocking: bool = False
    auto_fixed: bool = False
    content: str | None = None


# --- World / Characters ---
class WorldSettingUpdate(BaseModel):
    era_background: str | None = None
    power_system: dict[str, Any] | None = None
    factions: list[dict[str, Any]] | None = None
    key_rules: list[str] | None = None


class WorldSettingOut(BaseModel):
    id: UUID
    book_id: UUID
    era_background: str = ""
    power_system: dict[str, Any] = Field(default_factory=dict)
    factions: list[dict[str, Any]] = Field(default_factory=list)
    key_rules: list[str] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class CharacterOut(BaseModel):
    id: UUID
    book_id: UUID
    name: str
    appearance: str = ""
    personality_tags: list[str] = Field(default_factory=list)
    goals: str = ""
    golden_finger: str = ""
    weaknesses: str = ""
    relations: list[dict[str, Any]] = Field(default_factory=list)

    model_config = {"from_attributes": True}


# --- Character relationship graph ---
class CharacterGraphNode(BaseModel):
    id: str
    name: str
    character_id: UUID | None = None
    aliases: list[str] = Field(default_factory=list)
    identity: str = ""
    camp: str = ""
    roleLevel: str = "普通角色"
    status: str = "存活"
    firstAppear: int = 0
    lastAppear: int = 0
    emotion: str = ""
    color: str = "#5B8FF9"
    size: int = 40


class CharacterGraphEdge(BaseModel):
    id: str = ""
    source: str
    target: str
    relation: str
    relationType: str = "unknown"
    strength: int = Field(5, ge=1, le=10)
    bidirectional: bool = True
    color: str = "#8c8c8c"
    evidence: str = ""
    locked: bool = False


class RelationHistoryEntry(BaseModel):
    chapter: int
    relation: str
    strength: int = 5
    reason: str = ""


class RelationHistory(BaseModel):
    source: str
    target: str
    currentRelation: str
    history: list[RelationHistoryEntry] = Field(default_factory=list)


class CharacterGraphData(BaseModel):
    chapter: int = 0
    novelType: str = ""
    layoutSuggestion: dict[str, Any] = Field(default_factory=dict)
    nodes: list[CharacterGraphNode] = Field(default_factory=list)
    edges: list[CharacterGraphEdge] = Field(default_factory=list)
    relationHistories: list[RelationHistory] = Field(default_factory=list)
    updatedRelations: list[dict[str, Any]] = Field(default_factory=list)
    newCharacters: list[str] = Field(default_factory=list)
    removedOrInactiveCharacters: list[dict[str, Any]] = Field(default_factory=list)
    mainLoveLine: list[str] = Field(default_factory=list)
    villainNetwork: list[str] = Field(default_factory=list)
    campClusters: list[dict[str, Any]] = Field(default_factory=list)
    conflicts: list[dict[str, Any]] = Field(default_factory=list)
    pendingInferences: list[dict[str, Any]] = Field(default_factory=list)
    timelineChanges: list[dict[str, Any]] = Field(default_factory=list)
    characterDriftWarnings: list[dict[str, Any]] = Field(default_factory=list)
    mermaid: str = ""
    echarts: dict[str, Any] = Field(default_factory=dict)
    reactFlow: dict[str, Any] = Field(default_factory=dict)
    cytoscape: dict[str, Any] = Field(default_factory=dict)


class CharacterGraphSnapshotOut(BaseModel):
    id: UUID
    book_id: UUID
    chapter_id: UUID | None = None
    chapter_order: int = 0
    source: str = "seed"
    created_at: datetime
    graph: CharacterGraphData

    model_config = {"from_attributes": True}


class CharacterGraphSnapshotSummary(BaseModel):
    id: UUID
    book_id: UUID
    chapter_id: UUID | None = None
    chapter_order: int = 0
    source: str = "seed"
    created_at: datetime
    node_count: int = 0
    edge_count: int = 0


class CharacterGraphCorrectionCreate(BaseModel):
    source_name: str = Field(..., min_length=1, max_length=100)
    target_name: str = Field(..., min_length=1, max_length=100)
    relation: str = Field(..., min_length=1, max_length=100)
    strength: int = Field(5, ge=1, le=10)
    bidirectional: bool = True
    relation_type: str = "unknown"
    reason: str = ""
    chapter_order: int | None = None


class CharacterGraphCorrectionOut(BaseModel):
    id: UUID
    book_id: UUID
    source_name: str
    target_name: str
    relation: str
    strength: int
    bidirectional: bool
    relation_type: str
    reason: str
    chapter_order: int | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ForeshadowingCreate(BaseModel):
    description: str = Field(..., min_length=1, max_length=2000)
    status: str = "open"
    importance: str = "medium"
    planted_chapter_id: UUID | None = None


class ForeshadowingUpdate(BaseModel):
    description: str | None = Field(None, min_length=1, max_length=2000)
    status: str | None = None
    importance: str | None = None
    planted_chapter_id: UUID | None = None
    resolved_chapter_id: UUID | None = None


class ForeshadowingOut(BaseModel):
    id: UUID
    book_id: UUID
    description: str
    status: str
    importance: str
    planted_chapter_id: UUID | None
    resolved_chapter_id: UUID | None

    model_config = {"from_attributes": True}


class GenerationRunOut(BaseModel):
    id: UUID
    chapter_id: UUID
    status: str
    scene_plan_id: UUID | None = None
    beat_plan_id: UUID | None = None
    retrieved_memory_ids: list[str] = Field(default_factory=list)
    injected_foreshadowing: list[Any] = Field(default_factory=list)
    prompt_hash: str = ""
    model_id: str = ""
    token_usage: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime

    model_config = {"from_attributes": True}


class AiOperationRunOut(BaseModel):
    id: UUID
    book_id: UUID
    chapter_id: UUID | None = None
    generation_run_id: UUID | None = None
    operation_type: str
    status: str = "completed"
    product_label: str = ""
    audit_data: dict[str, Any] = Field(default_factory=dict)
    token_usage: dict[str, Any] = Field(default_factory=dict)
    model_id: str = ""
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ChapterContextSnapshotOut(BaseModel):
    id: UUID
    book_id: UUID
    chapter_id: UUID
    operation_id: UUID | None = None
    context_data: dict[str, Any] = Field(default_factory=dict)
    context_hash: str = ""
    version: str = "context-v1"
    created_at: datetime

    model_config = {"from_attributes": True}


class NovelDiagnosisReportOut(BaseModel):
    id: UUID
    book_id: UUID
    chapter_id: UUID | None = None
    operation_id: UUID | None = None
    report_data: dict[str, Any] = Field(default_factory=dict)
    status: str = "completed"
    score: int = 0
    created_at: datetime

    model_config = {"from_attributes": True}


class ChapterContinuitySnapshotOut(BaseModel):
    id: UUID
    book_id: UUID
    chapter_id: UUID
    operation_id: UUID | None = None
    chapter_order: int = 0
    snapshot_data: dict[str, Any] = Field(default_factory=dict)
    source: str = "manual_save"
    created_at: datetime

    model_config = {"from_attributes": True}


# --- Narrative State Engine ---
class NarrativeIssue(BaseModel):
    severity: str = "info"  # info | warn | block
    category: str = ""
    message: str = ""
    suggestion: str = ""
    source: str = "deterministic"


class StoryRuntimeStateOut(BaseModel):
    id: UUID
    book_id: UUID
    version: str = "nse-v1"
    state_data: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CharacterStateMachineOut(BaseModel):
    id: UUID
    book_id: UUID
    character_id: UUID
    state_data: dict[str, Any] = Field(default_factory=dict)
    transition_rules: list[dict[str, Any]] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CharacterRelationshipStateOut(BaseModel):
    id: UUID
    book_id: UUID
    source_character_id: UUID | None = None
    target_character_id: UUID | None = None
    relation_key: str
    relation_data: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class StoryTimelineSnapshotOut(BaseModel):
    id: UUID
    book_id: UUID
    chapter_id: UUID | None = None
    chapter_order: int = 0
    timeline_data: dict[str, Any] = Field(default_factory=dict)
    source: str = "runtime"
    created_at: datetime

    model_config = {"from_attributes": True}


class StoryArcStateOut(BaseModel):
    id: UUID
    book_id: UUID
    arc_key: str
    arc_name: str = ""
    arc_data: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ScenePlanOut(BaseModel):
    id: UUID
    book_id: UUID
    chapter_id: UUID
    plan_data: dict[str, Any] = Field(default_factory=dict)
    status: str = "planned"
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class BeatPlanOut(BaseModel):
    id: UUID
    book_id: UUID
    chapter_id: UUID
    scene_plan_id: UUID | None = None
    plan_data: dict[str, Any] = Field(default_factory=dict)
    status: str = "planned"
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ForeshadowGraphSnapshotOut(BaseModel):
    id: UUID
    book_id: UUID
    chapter_id: UUID | None = None
    chapter_order: int = 0
    graph_data: dict[str, Any] = Field(default_factory=dict)
    source: str = "runtime"
    created_at: datetime

    model_config = {"from_attributes": True}


class ConsistencyGateReportOut(BaseModel):
    id: UUID
    book_id: UUID
    chapter_id: UUID | None = None
    chapter_order: int = 0
    report_data: dict[str, Any] = Field(default_factory=dict)
    status: str = "passed"
    source: str = "gate"
    runtime_hash: str = ""
    scene_plan_hash: str = ""
    beat_plan_hash: str = ""
    created_at: datetime

    model_config = {"from_attributes": True}


class NarrativeStateEventOut(BaseModel):
    id: UUID
    book_id: UUID
    chapter_id: UUID | None = None
    chapter_order: int = 0
    event_type: str = "mutation"
    source: str = "system"
    mutation_hash: str = ""
    active: bool = True
    before_state: dict[str, Any] = Field(default_factory=dict)
    after_state: dict[str, Any] = Field(default_factory=dict)
    diff: dict[str, Any] = Field(default_factory=dict)
    payload: dict[str, Any] = Field(default_factory=dict)
    status: str = "applied"
    error: str = ""
    created_at: datetime

    model_config = {"from_attributes": True}


class StateMutationLogOut(BaseModel):
    id: UUID
    event_id: UUID | None = None
    book_id: UUID
    chapter_id: UUID | None = None
    chapter_order: int = 0
    mutation_hash: str = ""
    active: bool = True
    applied: bool = False
    before_state: dict[str, Any] = Field(default_factory=dict)
    after_state: dict[str, Any] = Field(default_factory=dict)
    diff: dict[str, Any] = Field(default_factory=dict)
    mutation_data: dict[str, Any] = Field(default_factory=dict)
    status: str = "preview"
    error: str = ""
    created_at: datetime

    model_config = {"from_attributes": True}


class NarrativeStateOverviewOut(BaseModel):
    runtime: StoryRuntimeStateOut
    character_machines: list[CharacterStateMachineOut] = Field(default_factory=list)
    relationship_states: list[CharacterRelationshipStateOut] = Field(default_factory=list)
    latest_timeline: StoryTimelineSnapshotOut | None = None
    arc_states: list[StoryArcStateOut] = Field(default_factory=list)
    latest_scene_plan: ScenePlanOut | None = None
    latest_beat_plan: BeatPlanOut | None = None
    latest_foreshadow_graph: ForeshadowGraphSnapshotOut | None = None
    latest_consistency_report: ConsistencyGateReportOut | None = None
    recent_events: list[NarrativeStateEventOut] = Field(default_factory=list)
    latest_mutation_log: StateMutationLogOut | None = None


class NarrativeRebuildOut(BaseModel):
    message: str
    runtime: StoryRuntimeStateOut
    character_machines: int = 0
    relationship_states: int = 0
    arc_states: int = 0
    timeline_snapshots: int = 0
    foreshadow_graph_snapshots: int = 0


# --- Training / Examples ---
class ExampleFragmentCreate(BaseModel):
    content: str
    scene_tags: list[str] = Field(default_factory=list)
    emotion_tags: list[str] = Field(default_factory=list)
    word_count: int | None = None
    technique_annotation: str = ""


class ExampleFragmentOut(BaseModel):
    id: UUID
    content: str
    scene_tags: list[str]
    emotion_tags: list[str]
    word_count: int | None
    technique_annotation: str
    created_at: datetime

    model_config = {"from_attributes": True}


class StyleBootstrapRequest(BaseModel):
    fragments: list[str] = Field(..., min_length=1, max_length=5)


class StyleProfileOut(BaseModel):
    id: UUID
    book_id: UUID
    constraints: dict[str, Any]
    few_shot_ids: list[str] = Field(default_factory=list)

    model_config = {"from_attributes": True}


# --- Quality ---
class DimensionScore(BaseModel):
    dimension: str
    score: float
    max_score: float = 10.0
    details: str = ""
    passed: bool = True


class QualityReport(BaseModel):
    chapter_id: UUID | None = None
    overall_score: float
    dimensions: list[DimensionScore]
    suggestions: list[str] = Field(default_factory=list)


class ReviewerVerdict(BaseModel):
    """单个评审模型的连续性联合评审结果。"""
    provider: str
    model: str
    label: str = ""
    ok: bool = True
    overall_score: float = 0.0
    summary: str = ""
    dimensions: list[DimensionScore] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
    error: str = ""
    continuity_sections: dict[str, Any] = Field(
        default_factory=dict,
        description="八维连续性评审原始 JSON 分段",
    )
    top_issue: str = ""
    rewrite_recommendation: str = ""


class PeerReviewReport(BaseModel):
    """多 AI 连续性联合评审汇总。"""
    target_type: str  # chapter | outline
    target_id: UUID | None = None
    creator_provider: str = ""
    consensus_score: float = 0.0
    reviews: list[ReviewerVerdict] = Field(default_factory=list)
    merged_suggestions: list[str] = Field(default_factory=list)


class ChapterPeerReviewRequest(BaseModel):
    content: str | None = Field(None, description="不传则使用库中正文；可传编辑器当前文本")


class PeerReviewSynthesizeRequest(BaseModel):
    """将连续性联合评审结果交由主创作模型消化为主创理解。"""
    report: PeerReviewReport
    content: str | None = Field(None, description="可选：编辑器当前正文节选，供主创对照")


class CreatorInterpretationOut(BaseModel):
    """主创作对评审意见的理解与改稿导向。"""
    interpretation: str = Field(description="主创理解全文，可供用户手动修正")
    provider: str = ""
    model: str = ""


# --- Polish ---
class PolishRequest(BaseModel):
    level: PolishLevel
    text: str
    target_style: str = ""
    selection_start: int | None = None
    selection_end: int | None = None


class PolishResult(BaseModel):
    original: str
    polished: str
    diff_ops: list[dict[str, Any]] = Field(default_factory=list)


# --- Feedback ---
class FeedbackCreate(BaseModel):
    chapter_id: UUID
    rating: FeedbackRating
    span_start: int
    span_end: int
    comment: str = ""


class FeedbackOut(BaseModel):
    id: UUID
    chapter_id: UUID
    rating: str
    span_start: int
    span_end: int
    comment: str
    context_window: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime

    model_config = {"from_attributes": True}


# --- Memory context (debug) ---
class MemoryContextOut(BaseModel):
    critical: dict[str, Any]
    short_term: list[str]
    long_term: list[dict[str, Any]]
    few_shot: list[dict[str, Any]]
    retrieved_memory_ids: list[str] = Field(default_factory=list)


# --- Analytics ---
class ChapterAnalytics(BaseModel):
    chapter_id: UUID
    readability_score: float
    shuangdian_density: list[dict[str, Any]]
    emotion_curve: list[dict[str, Any]]
    slow_sections: list[dict[str, Any]]


# --- Training export ---
class TrainingExportRequest(BaseModel):
    dataset_name: str
    fragment_ids: list[UUID] = Field(default_factory=list)
    format: str = "llamafactory"


class ModelTrainRequest(BaseModel):
    dataset_id: UUID
    base_model: str = "Qwen/Qwen2.5-7B-Instruct"
    method: str = "lora"  # lora | dpo
    book_id: UUID | None = None


class ModelVersionOut(BaseModel):
    id: UUID
    name: str
    base_model: str
    adapter_path: str
    method: str
    book_id: UUID | None
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


# --- Workspace ---
class WorkspaceCreate(BaseModel):
    name: str


class BookMemberAssign(BaseModel):
    user_id: UUID
    role: str = "editor"
    chapter_id: UUID | None = None


# --- Export ---
class ExportRequest(BaseModel):
    book_id: UUID
    format: str = "txt"  # txt | md | docx


class ChapterImportOut(BaseModel):
    message: str
    imported: int
    skipped: int = 0
    mode: str
    chapter_ids: list[UUID] = Field(default_factory=list)
