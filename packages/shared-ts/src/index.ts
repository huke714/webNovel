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

export type Chapter = {
  id: string;
  book_id: string;
  volume_id: string | null;
  order_index: number;
  title: string;
  content: string;
  outline_snapshot: Record<string, unknown>;
  generation_meta: Record<string, unknown>;
  status: string;
  summary: string;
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
