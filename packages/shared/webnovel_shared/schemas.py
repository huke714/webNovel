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


# --- Chapters ---
class ChapterOutlineSnapshot(BaseModel):
    core_events: list[str] = Field(default_factory=list)
    shuangdian_type: str = ""
    emotion_curve: list[str] = Field(default_factory=list)
    foreshadowing_ids: list[str] = Field(default_factory=list)
    target_words: int = 3000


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
    last_regenerate_mode: str = ""
    last_user_feedback: str = ""


class ChapterOut(BaseModel):
    id: UUID
    book_id: UUID
    volume_id: UUID | None
    order_index: int
    title: str
    content: str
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


class ChapterTitleGenerateOut(BaseModel):
    title: str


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


class ConsistencyReportOut(BaseModel):
    chapter_id: UUID
    issues: list[ConsistencyIssue] = Field(default_factory=list)
    has_blocking: bool = False
    auto_fixed: bool = False
    content: str | None = None


# --- World / Characters ---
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


class ForeshadowingOut(BaseModel):
    id: UUID
    book_id: UUID
    description: str
    status: str
    importance: str
    planted_chapter_id: UUID | None
    resolved_chapter_id: UUID | None

    model_config = {"from_attributes": True}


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
    """单个评审模型的打分与意见。"""
    provider: str
    model: str
    label: str = ""
    ok: bool = True
    overall_score: float = 0.0
    summary: str = ""
    dimensions: list[DimensionScore] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
    error: str = ""


class PeerReviewReport(BaseModel):
    """多 AI 并行评审汇总。"""
    target_type: str  # chapter | outline
    target_id: UUID | None = None
    creator_provider: str = ""
    consensus_score: float = 0.0
    reviews: list[ReviewerVerdict] = Field(default_factory=list)
    merged_suggestions: list[str] = Field(default_factory=list)


class ChapterPeerReviewRequest(BaseModel):
    content: str | None = Field(None, description="不传则使用库中正文；可传编辑器当前文本")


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
