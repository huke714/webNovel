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

export type DiagnosisIssue = {
  id: string;
  rule_id: string;
  dimension: string;
  severity: string;
  category: string;
  message: string;
  suggestion: string;
  span_hint: string;
  source: string;
  priority: number;
  fixable: boolean;
};

export type DiagnosisMetrics = {
  word_count: number;
  dialogue_ratio: number;
  environment_ratio: number;
  inner_monologue_ratio: number;
  conflict_hits: number;
  hook_hits: number;
  shuangdian_hits: number;
  longest_flat_segment: number;
  rule_score: number;
  dimension_scores: Record<string, number>;
};

export type DiagnosisSnapshotMeta = {
  version: string;
  issues: DiagnosisIssue[];
  metrics: DiagnosisMetrics;
  insights?: DiagnosisInsight[];
  score: number;
  passed: boolean;
  has_blocking: boolean;
  checked_at: string | null;
  content_hash: string;
  summary: string;
  auto_fixed: boolean;
  repair_attempts: number;
  rule_pack_id?: string;
  rule_pack_label?: string;
  rule_pack_ids?: string[];
};

export type DiagnosisReportOut = {
  chapter_id: string;
  issues: DiagnosisIssue[];
  metrics: DiagnosisMetrics;
  insights?: DiagnosisInsight[];
  score: number;
  passed: boolean;
  has_blocking: boolean;
  summary: string;
  version: string;
  auto_fixed: boolean;
  repair_attempts: number;
  content: string | null;
  rule_pack_id?: string;
  rule_pack_label?: string;
};

export type DiagnosisFixRequest = {
  issue_ids: string[];
  severity_filter: string;
  auto_apply: boolean;
};

export type DiagnosisInsight = {
  plugin_id: string;
  title: string;
  dimension: string;
  summary: string;
  data: Record<string, unknown>;
};

export type RulePackOut = {
  pack_id: string;
  pack_label: string;
  pack_ids: string[];
  weights: Record<string, number>;
  rules_version: string;
};

export type DiagnosisFixPreviewRequest = {
  issue_id: string;
};

export type DiagnosisFixPreviewOut = {
  chapter_id: string;
  issue_id: string;
  rule_id: string;
  original_span: string;
  proposed_span: string;
  change_summary: string;
  chapter_before: string;
  chapter_after: string;
  span_start: number;
  span_end: number;
};

export type DiagnosisFixApplyRequest = {
  issue_id: string;
  chapter_after?: string | null;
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

export type ChapterReferenceSyncOut = {
  summary_updated: boolean;
  outline_synced: boolean;
  message: string;
};

export type ChapterUpdateOut = {
  chapter: Chapter;
  reference_sync?: ChapterReferenceSyncOut | null;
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
  diagnosis_snapshot?: DiagnosisSnapshotMeta | null;
  diagnosis_auto_fixed?: boolean;
  reference_synced_at?: string | null;
  reference_summary_synced?: boolean;
  reference_outline_synced?: boolean;
  last_regenerate_mode: string;
  last_user_feedback: string;
  narrative_state_version?: string;
  narrative_state_mutation?: Record<string, unknown>;
  narrative_state_mutation_hash?: string;
  narrative_state_mutation_applied?: boolean;
  narrative_state_mutation_applied_at?: string | null;
  narrative_state_post_check?: Record<string, unknown>;
  scene_plan_id?: string;
  beat_plan_id?: string;
  generation_run_id?: string;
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
  diagnosis_issues?: DiagnosisIssue[];
  diagnosis_metrics?: DiagnosisMetrics;
  diagnosis_score?: number;
  diagnosis_passed?: boolean;
  diagnosis_auto_fixed?: boolean;
  diagnosis_repair_attempts?: number;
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
  has_content?: boolean;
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

export type OutlineGenerateOut = {
  message: string;
  chapter_count: number;
  replaced: boolean;
  target_chapter_count?: number | null;
};

export type OutlinePlanStepGenerateOut = {
  message: string;
  step_index: number;
  start: number;
  end: number;
  generated_count: number;
  removed_in_stage?: number;
  preserved_prior_count?: number;
  preserve_prior_chapters?: boolean;
  book_chapter_count: number;
  target_chapter_count?: number | null;
  all_steps_done?: boolean;
  foreshadowings_count?: number;
  plan?: OutlinePlanOut | null;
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

export type ForeshadowingCreate = {
  description: string;
  status?: string;
  importance?: string;
  planted_chapter_id?: string | null;
};

export type ForeshadowingUpdate = {
  description?: string;
  status?: string;
  importance?: string;
  planted_chapter_id?: string | null;
  resolved_chapter_id?: string | null;
};

export type GenerationRunAudit = {
  id: string;
  chapter_id: string;
  status: string;
  scene_plan_id: string | null;
  beat_plan_id: string | null;
  retrieved_memory_ids: string[];
  injected_foreshadowing: unknown[];
  prompt_hash: string;
  model_id: string;
  token_usage: Record<string, unknown>;
  created_at: string;
};

export type AiOperationRun = {
  id: string;
  book_id: string;
  chapter_id?: string | null;
  generation_run_id?: string | null;
  operation_type: string;
  status: string;
  product_label: string;
  audit_data: Record<string, unknown>;
  token_usage: Record<string, unknown>;
  model_id: string;
  created_at: string;
  updated_at: string;
};

export type ChapterContextSnapshot = {
  id: string;
  book_id: string;
  chapter_id: string;
  operation_id?: string | null;
  context_data: Record<string, unknown>;
  context_hash: string;
  version: string;
  created_at: string;
};

export type NovelDiagnosisReport = {
  id: string;
  book_id: string;
  chapter_id?: string | null;
  operation_id?: string | null;
  report_data: Record<string, unknown>;
  status: string;
  score: number;
  created_at: string;
};

export type ChapterContinuitySnapshot = {
  id: string;
  book_id: string;
  chapter_id: string;
  operation_id?: string | null;
  chapter_order: number;
  snapshot_data: Record<string, unknown>;
  source: string;
  created_at: string;
};

export type NarrativeIssue = {
  severity: string;
  category: string;
  message: string;
  suggestion?: string;
  source?: string;
};

export type StoryRuntimeState = {
  id: string;
  book_id: string;
  version: string;
  state_data: Record<string, unknown>;
  created_at: string;
  updated_at: string;
};

export type CharacterStateMachine = {
  id: string;
  book_id: string;
  character_id: string;
  state_data: Record<string, unknown>;
  transition_rules: Array<Record<string, unknown>>;
  created_at: string;
  updated_at: string;
};

export type CharacterRelationshipState = {
  id: string;
  book_id: string;
  source_character_id?: string | null;
  target_character_id?: string | null;
  relation_key: string;
  relation_data: Record<string, unknown>;
  created_at: string;
  updated_at: string;
};

export type StoryTimelineSnapshot = {
  id: string;
  book_id: string;
  chapter_id?: string | null;
  chapter_order: number;
  timeline_data: Record<string, unknown>;
  source: string;
  created_at: string;
};

export type StoryArcState = {
  id: string;
  book_id: string;
  arc_key: string;
  arc_name: string;
  arc_data: Record<string, unknown>;
  created_at: string;
  updated_at: string;
};

export type ScenePlan = {
  id: string;
  book_id: string;
  chapter_id: string;
  plan_data: Record<string, unknown>;
  status: string;
  created_at: string;
  updated_at: string;
};

export type BeatPlan = {
  id: string;
  book_id: string;
  chapter_id: string;
  scene_plan_id?: string | null;
  plan_data: Record<string, unknown>;
  status: string;
  created_at: string;
  updated_at: string;
};

export type ForeshadowGraphSnapshot = {
  id: string;
  book_id: string;
  chapter_id?: string | null;
  chapter_order: number;
  graph_data: Record<string, unknown>;
  source: string;
  created_at: string;
};

export type ConsistencyGateReport = {
  id: string;
  book_id: string;
  chapter_id?: string | null;
  chapter_order: number;
  report_data: Record<string, unknown>;
  status: string;
  source: string;
  runtime_hash?: string;
  scene_plan_hash?: string;
  beat_plan_hash?: string;
  created_at: string;
};

export type NarrativeStateEvent = {
  id: string;
  book_id: string;
  chapter_id?: string | null;
  chapter_order: number;
  event_type: string;
  source: string;
  mutation_hash: string;
  active: boolean;
  before_state: Record<string, unknown>;
  after_state: Record<string, unknown>;
  diff: Record<string, unknown>;
  payload: Record<string, unknown>;
  status: string;
  error: string;
  created_at: string;
};

export type StateMutationLog = {
  id: string;
  event_id?: string | null;
  book_id: string;
  chapter_id?: string | null;
  chapter_order: number;
  mutation_hash: string;
  active: boolean;
  applied: boolean;
  before_state: Record<string, unknown>;
  after_state: Record<string, unknown>;
  diff: Record<string, unknown>;
  mutation_data: Record<string, unknown>;
  status: string;
  error: string;
  created_at: string;
};

export type NarrativeStateOverview = {
  runtime: StoryRuntimeState;
  character_machines: CharacterStateMachine[];
  relationship_states: CharacterRelationshipState[];
  latest_timeline?: StoryTimelineSnapshot | null;
  arc_states: StoryArcState[];
  latest_scene_plan?: ScenePlan | null;
  latest_beat_plan?: BeatPlan | null;
  latest_foreshadow_graph?: ForeshadowGraphSnapshot | null;
  latest_consistency_report?: ConsistencyGateReport | null;
  recent_events: NarrativeStateEvent[];
  latest_mutation_log?: StateMutationLog | null;
};

export type NarrativeRebuildResult = {
  message: string;
  runtime: StoryRuntimeState;
  character_machines: number;
  relationship_states: number;
  arc_states: number;
  timeline_snapshots: number;
  foreshadow_graph_snapshots: number;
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
  dimensions: { dimension: string; score: number; max_score?: number; details: string; passed: boolean }[];
  suggestions: string[];
  error: string;
  continuity_sections?: Record<string, Record<string, unknown>>;
  top_issue?: string;
  rewrite_recommendation?: string;
};

export type PeerReviewReport = {
  target_type: string;
  target_id: string | null;
  creator_provider: string;
  consensus_score: number;
  reviews: ReviewerVerdict[];
  merged_suggestions: string[];
};

export type PeerReviewSynthesizeRequest = {
  report: PeerReviewReport;
  content?: string | null;
};

export type CreatorInterpretationOut = {
  interpretation: string;
  provider?: string;
  model?: string;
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
