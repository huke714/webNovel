export type TitleSuggestResult = {
  recommended: string;
  candidates: { title: string; reason: string; confidence: number }[];
};
