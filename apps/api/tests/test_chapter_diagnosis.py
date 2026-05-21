"""Tests for unified chapter diagnosis issue utilities."""

from webnovel_shared.schemas import ConsistencyIssue, PaceIssue

from app.services.chapter_diagnosis.issue_utils import (
    compute_health_score,
    consistency_to_diagnosis,
    merge_issues,
    normalize_severity,
    pace_to_diagnosis,
    split_legacy_issues,
)


def test_normalize_severity():
    assert normalize_severity("block") == "error"
    assert normalize_severity("warn") == "warning"


def test_merge_issues_dedupes_by_id():
    a = pace_to_diagnosis(
        PaceIssue(severity="warn", category="weak_hook", message="钩子弱")
    )
    b = pace_to_diagnosis(
        PaceIssue(severity="block", category="weak_hook", message="钩子弱")
    )
    merged = merge_issues([a], [b])
    assert len(merged) == 1
    assert merged[0].severity == "error"


def test_split_legacy_issues():
    issues = [
        pace_to_diagnosis(
            PaceIssue(severity="block", category="missing_progress", message="无推进")
        ),
        consistency_to_diagnosis(
            ConsistencyIssue(severity="block", category="timeline", message="时间错乱")
        ),
    ]
    pace_raw, cons_raw = split_legacy_issues(issues)
    assert len(pace_raw) == 1
    assert len(cons_raw) == 1
    assert pace_raw[0]["severity"] == "block"
    assert cons_raw[0]["category"] == "timeline"


def test_health_score():
    issues = [
        pace_to_diagnosis(
            PaceIssue(severity="block", category="missing_progress", message="x")
        ),
        pace_to_diagnosis(
            PaceIssue(severity="warn", category="weak_hook", message="y")
        ),
    ]
    assert compute_health_score(issues) == 80.0
