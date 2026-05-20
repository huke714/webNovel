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

export type ChapterOutlineSnapshot = {
  core_events: string[];
  shuangdian_type: string;
  emotion_curve: string[];
  foreshadowing_ids: string[];
  target_words: number;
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
