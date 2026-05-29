/**
 * Phase 4 product flags — backend not wired in workbench yet.
 * Enable individually when implementing ecosystem features.
 */
export const PRODUCT_ROADMAP = {
  payoffHeatmap: false,
  settingVersionDiff: false,
  workspaceCollaboration: false,
  trainingFeedbackUi: false,
} as const;

export type RoadmapFeature = keyof typeof PRODUCT_ROADMAP;
