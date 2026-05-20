export { BOOK_GENRES, type GenreItem, type GenreSuggestResult } from "./genres";
export { type TitleSuggestResult } from "./titles";

export type Book = {
  id: string;
  title: string;
  genre: string;
  target_words: number;
  logline: string;
  metadata: Record<string, unknown>;
  created_at: string;
};

export type NovelConfig = {
  novel_type: string;
  platform: string;
  pace: string;
  style: string;
  emotion_density: number;
  dialogue_ratio: number;
  environment_ratio: number;
  inner_monologue_ratio: number;
  conflict_ratio: number;
  hook_density: number;
  twist_frequency: number;
  chapter_words: number;
  plot_drive: string[];
  forbidden: string[];
  shuangdian: string[];
  hook_types: string[];
  rhythm_rules: string[];
  version: string;
};

export type ChapterCard = {
  core_event: string;
  core_events: string[];
  conflict: string;
  shuangdian: string;
  gain: string;
  hook: string;
  forbidden: string[];
  rule_tags: string[];
};

export type PaceIssue = {
  severity: string;
  category: string;
  message: string;
  suggestion: string;
  span_hint: string;
};

export type PaceMetrics = {
  word_count: number;
  action_hits: number;
  conflict_hits: number;
  hook_hits: number;
  shuangdian_hits: number;
  dialogue_ratio: number;
  environment_ratio: number;
  inner_monologue_ratio: number;
  longest_flat_segment: number;
  rule_score: number;
};

export type PaceReportOut = {
  chapter_id: string;
  issues: PaceIssue[];
  metrics: PaceMetrics;
  passed: boolean;
  has_blocking: boolean;
  auto_fixed: boolean;
  repair_attempts: number;
  content: string | null;
};

export type BookRuleAnalyticsChapter = {
  chapter_id: string;
  order_index: number;
  title: string;
  has_content: boolean;
  checked: boolean;
  pace_passed: boolean;
  issue_count: number;
  blocking_count: number;
  warning_count: number;
  rule_engine_version: string;
};

export type BookRuleAnalyticsOut = {
  book_id: string;
  chapter_count: number;
  generated_count: number;
  checked_count: number;
  passed_count: number;
  pass_rate: number;
  issue_counts: Record<string, number>;
  severity_counts: Record<string, number>;
  unchecked_chapters: BookRuleAnalyticsChapter[];
  version_mismatch_chapters: BookRuleAnalyticsChapter[];
  chapters: BookRuleAnalyticsChapter[];
};

export type ChapterOutlineSnapshot = {
  core_events: string[];
  shuangdian_type: string;
  emotion_curve: string[];
  foreshadowing_ids: string[];
  target_words: number;
  conflict: string;
  gain: string;
  hook: string;
  forbidden: string[];
  rule_tags: string[];
  chapter_card: ChapterCard;
};

export type ChapterGenerationMeta = {
  state: {
    phase: string;
    run_status: string;
    updated_at: string | null;
    last_error: string;
  };
  model_id: string;
  prompt_hash: string;
  token_usage: Record<string, unknown>;
  consistency_issues: Array<Record<string, unknown>>;
  consistency_checked_at: string | null;
  consistency_auto_fixed: boolean;
  pace_issues: PaceIssue[];
  pace_metrics: PaceMetrics;
  pace_passed: boolean;
  pace_auto_fixed: boolean;
  pace_checked_at: string | null;
  pace_repair_attempts: number;
  rule_engine_version: string;
  last_regenerate_mode: string;
  last_user_feedback: string;
};

export type ConsistencyIssue = {
  severity: string;
  category: string;
  message: string;
  span_hint: string;
};

export type ChapterGenerateResult = {
  title: string;
  content: string;
  summary: string;
  new_foreshadowing: Array<{ desc: string; importance: string }>;
  resolved_foreshadowing_ids: string[];
  character_state_updates: Array<{ character_id: string; changes: Record<string, unknown> }>;
  emotion_curve_actual: string[];
  consistency_issues: ConsistencyIssue[];
  consistency_auto_fixed: boolean;
  pace_issues: PaceIssue[];
  pace_metrics: PaceMetrics;
  pace_passed: boolean;
  pace_auto_fixed: boolean;
  pace_repair_attempts: number;
};

export type ConsistencyReportOut = {
  chapter_id: string;
  issues: ConsistencyIssue[];
  has_blocking: boolean;
  auto_fixed: boolean;
  content: string | null;
};

export type Chapter = {
  id: string;
  book_id: string;
  volume_id: string | null;
  order_index: number;
  title: string;
  content: string;
  outline_snapshot: ChapterOutlineSnapshot;
  generation_meta: ChapterGenerationMeta;
  status: string;
  summary: string;
};

export type OutlinePlanStepOut = {
  index: number;
  start: number;
  end: number;
  theme: string;
  chapter_count: number;
  status: string;
  generated_at?: string | null;
  milestones: string[];
  closing_hook: string;
};

export type OutlinePlanOut = {
  target_chapter_count: number;
  extra_feedback: string;
  steps: OutlinePlanStepOut[];
  max_generated_order: number;
  foreshadowings_count?: number | null;
  created_at?: string | null;
  updated_at?: string | null;
};

export type Foreshadowing = {
  id: string;
  book_id: string;
  description: string;
  status: string;
  importance: string;
  planted_chapter_id: string | null;
  resolved_chapter_id: string | null;
};

export type QualityReport = {
  overall_score: number;
  dimensions: { dimension: string; score: number; details: string; passed: boolean }[];
  suggestions: string[];
};

export type ReviewerVerdict = {
  provider: string;
  model: string;
  label: string;
  ok: boolean;
  overall_score: number;
  summary: string;
  dimensions: { dimension: string; score: number; details: string; passed: boolean }[];
  suggestions: string[];
  error: string;
};

export type PeerReviewReport = {
  target_type: string;
  target_id: string | null;
  creator_provider: string;
  consensus_score: number;
  reviews: ReviewerVerdict[];
  merged_suggestions: string[];
};

export type PolishLevel = "l1" | "l2" | "l3" | "l4";

export type CharacterGraphNode = {
  id: string;
  name: string;
  character_id?: string | null;
  aliases?: string[];
  identity?: string;
  camp?: string;
  roleLevel?: string;
  status?: string;
  firstAppear?: number;
  lastAppear?: number;
  emotion?: string;
  color?: string;
  size?: number;
};

export type CharacterGraphEdge = {
  id?: string;
  source: string;
  target: string;
  relation: string;
  relationType?: string;
  strength?: number;
  bidirectional?: boolean;
  color?: string;
  evidence?: string;
  locked?: boolean;
};

export type RelationHistoryEntry = {
  chapter: number;
  relation: string;
  strength?: number;
  reason?: string;
};

export type RelationHistory = {
  source: string;
  target: string;
  currentRelation: string;
  history: RelationHistoryEntry[];
};

export type CharacterGraphData = {
  chapter: number;
  novelType?: string;
  layoutSuggestion?: Record<string, unknown>;
  nodes: CharacterGraphNode[];
  edges: CharacterGraphEdge[];
  relationHistories?: RelationHistory[];
  updatedRelations?: Array<Record<string, unknown>>;
  newCharacters?: string[];
  removedOrInactiveCharacters?: Array<Record<string, unknown>>;
  mainLoveLine?: string[];
  villainNetwork?: string[];
  campClusters?: Array<Record<string, unknown>>;
  conflicts?: Array<Record<string, unknown>>;
  pendingInferences?: Array<Record<string, unknown>>;
  timelineChanges?: Array<Record<string, unknown>>;
  characterDriftWarnings?: Array<Record<string, unknown>>;
  mermaid?: string;
  echarts?: Record<string, unknown>;
  reactFlow?: { nodes: unknown[]; edges: unknown[] };
  cytoscape?: Record<string, unknown>;
};

export type CharacterGraphSnapshot = {
  id: string;
  book_id: string;
  chapter_id: string | null;
  chapter_order: number;
  source: string;
  created_at: string;
  graph: CharacterGraphData;
};

export type CharacterGraphSnapshotSummary = {
  id: string;
  book_id: string;
  chapter_id: string | null;
  chapter_order: number;
  source: string;
  created_at: string;
  node_count: number;
  edge_count: number;
};

export type CharacterGraphCorrectionCreate = {
  source_name: string;
  target_name: string;
  relation: string;
  strength?: number;
  bidirectional?: boolean;
  relation_type?: string;
  reason?: string;
  chapter_order?: number | null;
};

export type Character = {
  id: string;
  book_id: string;
  name: string;
  appearance?: string;
  personality_tags?: string[];
  goals?: string;
  golden_finger?: string;
  weaknesses?: string;
  relations?: Array<Record<string, unknown>>;
};
