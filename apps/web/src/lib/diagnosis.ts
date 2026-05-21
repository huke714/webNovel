import type {
  Chapter,
  ConsistencyIssue,
  DiagnosisInsight,
  DiagnosisIssue,
  DiagnosisMetrics,
  PaceIssue,
} from "@webnovel/shared";

export function normalizeSeverity(raw: string): string {
  const s = (raw || "warning").toLowerCase();
  if (s === "block" || s === "error") return "error";
  if (s === "warn" || s === "warning") return "warning";
  return "info";
}

function paceToDiagnosis(issue: PaceIssue, idx: number): DiagnosisIssue {
  return {
    id: `pace-${issue.category}-${idx}`,
    rule_id: `pace.${issue.category}`,
    dimension: "plot",
    severity: normalizeSeverity(issue.severity),
    category: issue.category,
    message: issue.message,
    suggestion: issue.suggestion || "",
    span_hint: issue.span_hint || "",
    source: "deterministic",
    priority: 50,
    fixable: true,
  };
}

function consistencyToDiagnosis(issue: ConsistencyIssue, idx: number): DiagnosisIssue {
  return {
    id: `consistency-${issue.category}-${idx}`,
    rule_id: `consistency.${issue.category}`,
    dimension: "continuity",
    severity: normalizeSeverity(issue.severity),
    category: issue.category,
    message: issue.message,
    suggestion: "",
    span_hint: issue.span_hint || "",
    source: "llm",
    priority: 25,
    fixable: true,
  };
}

export function diagnosisFromChapter(ch: Chapter): {
  issues: DiagnosisIssue[];
  metrics: DiagnosisMetrics | null;
  score: number | null;
  summary: string;
  insights: DiagnosisInsight[];
  rulePackLabel: string;
} {
  const snap = ch.generation_meta?.diagnosis_snapshot;
  if (snap && Array.isArray(snap.issues)) {
    return {
      issues: snap.issues as DiagnosisIssue[],
      metrics: (snap.metrics as DiagnosisMetrics) ?? null,
      score: typeof snap.score === "number" ? snap.score : null,
      summary: snap.summary || "",
      insights: (snap.insights as DiagnosisInsight[]) || [],
      rulePackLabel: snap.rule_pack_label || "",
    };
  }
  const pace = (ch.generation_meta?.pace_issues || []) as PaceIssue[];
  const cons = (ch.generation_meta?.consistency_issues || []) as ConsistencyIssue[];
  const issues = [
    ...pace.map((p, i) => paceToDiagnosis(p, i)),
    ...cons.map((c, i) => consistencyToDiagnosis(c, i)),
  ];
  const pm = ch.generation_meta?.pace_metrics;
  const metrics: DiagnosisMetrics | null = pm
    ? {
        word_count: pm.word_count ?? 0,
        dialogue_ratio: pm.dialogue_ratio ?? 0,
        environment_ratio: pm.environment_ratio ?? 0,
        inner_monologue_ratio: pm.inner_monologue_ratio ?? 0,
        conflict_hits: pm.conflict_hits ?? 0,
        hook_hits: pm.hook_hits ?? 0,
        shuangdian_hits: pm.shuangdian_hits ?? 0,
        longest_flat_segment: pm.longest_flat_segment ?? 0,
        rule_score: pm.rule_score ?? 0,
        dimension_scores: {},
      }
    : null;
  const errorN = issues.filter((i) => i.severity === "error").length;
  const warnN = issues.filter((i) => i.severity === "warning").length;
  const score =
    issues.length === 0
      ? null
      : Math.max(0, 100 - errorN * 15 - warnN * 5);
  return {
    issues,
    metrics,
    score,
    summary:
      issues.length === 0
        ? ""
        : `健康分 ${score ?? "—"}，${errorN} 项必须修复，${warnN} 项建议优化。`,
    insights: [],
    rulePackLabel: "",
  };
}

export function diagnosisResultMessage(
  issues: DiagnosisIssue[],
  autoFixed?: boolean
): string {
  if (autoFixed) {
    return "已自动修复严重问题，请过目正文并可再次诊断确认。";
  }
  if (issues.length === 0) return "诊断通过，未发现需要处理的问题。";
  const errors = issues.filter((i) => i.severity === "error").length;
  return errors > 0
    ? `发现 ${issues.length} 项问题（${errors} 项必须修复），可点击「修复全部严重项」。`
    : `发现 ${issues.length} 项优化建议，可手动修改或使用重生成。`;
}
