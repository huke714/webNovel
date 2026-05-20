from __future__ import annotations

import re

from webnovel_shared.schemas import ChapterCard, NovelConfig, PaceIssue, PaceMetrics

ACTION_PATTERNS = [
    r"决定",
    r"拿出",
    r"发现",
    r"质问",
    r"逼问",
    r"出手",
    r"反击",
    r"揭穿",
    r"赶到",
    r"闯入",
    r"签字",
    r"突破",
    r"破解",
    r"追查",
]

CONFLICT_PATTERNS = [
    r"冷笑",
    r"怒",
    r"质问",
    r"拒",
    r"威胁",
    r"争",
    r"冲突",
    r"对峙",
    r"不服",
    r"反驳",
    r"阻拦",
    r"逼",
]

HOOK_PATTERNS = [
    r"？",
    r"！",
    r"然而",
    r"不料",
    r"忽然",
    r"就在这时",
    r"竟然",
    r"秘密",
    r"真相",
    r"危机",
    r"身后",
]

ENV_PATTERNS = [r"月色", r"夜色", r"风", r"雨", r"院", r"天空", r"云", r"灯火", r"花", r"香"]
INNER_PATTERNS = [r"心中", r"心里", r"想起", r"以为", r"觉得", r"不由得", r"仿佛", r"回忆", r"前世"]


def evaluate_pace(
    text: str,
    *,
    config: NovelConfig,
    chapter_card: ChapterCard,
    slow_brake: bool = False,
) -> list[PaceIssue]:
    issues, _metrics = evaluate_pace_with_metrics(
        text,
        config=config,
        chapter_card=chapter_card,
        slow_brake=slow_brake,
    )
    return issues


def evaluate_pace_with_metrics(
    text: str,
    *,
    config: NovelConfig,
    chapter_card: ChapterCard,
    slow_brake: bool = False,
) -> tuple[list[PaceIssue], PaceMetrics]:
    plain = re.sub(r"\s+", "\n", (text or "").strip())
    issues: list[PaceIssue] = []
    length = len(plain)
    if length <= 0:
        return [
            PaceIssue(
                severity="block",
                category="empty_content",
                message="章节正文为空",
                suggestion="重新生成本章正文",
            )
        ], PaceMetrics()

    action_hits = _count_patterns(plain, ACTION_PATTERNS)
    conflict_hits = _count_patterns(plain, CONFLICT_PATTERNS)
    hook_hits = _count_patterns(plain[-300:], HOOK_PATTERNS)
    shuang_hits = _count_patterns(plain, list(chapter_card.rule_tags) + [chapter_card.shuangdian] + config.shuangdian)
    env_ratio = _pattern_ratio(plain, ENV_PATTERNS)
    inner_ratio = _pattern_ratio(plain, INNER_PATTERNS)
    dialogue_ratio = _dialogue_ratio(plain)
    flat_len = _longest_flat_segment(plain)

    if action_hits < 1 and not slow_brake:
        issues.append(
            PaceIssue(
                severity="block",
                category="missing_progress",
                message="当前章节缺少明确剧情推进信号",
                suggestion=f"围绕「{chapter_card.core_event}」加入可见行动、发现或局势变化",
            )
        )
    if conflict_hits < 1 and config.conflict_ratio >= 0.5 and not slow_brake:
        issues.append(
            PaceIssue(
                severity="block",
                category="missing_conflict",
                message="当前章节缺少冲突或对峙",
                suggestion=f"落实章节卡冲突：{chapter_card.conflict}",
            )
        )
    if dialogue_ratio + 0.12 < config.dialogue_ratio and config.dialogue_ratio >= 0.45 and not slow_brake:
        issues.append(
            PaceIssue(
                severity="warn",
                category="low_dialogue_ratio",
                message=f"对话占比偏低，约 {round(dialogue_ratio * 100)}%，目标约 {round(config.dialogue_ratio * 100)}%",
                suggestion="增加对白交锋，用对话推动冲突、信息增量和人物关系变化",
            )
        )
    if hook_hits < 1 and config.hook_density >= 0.6:
        issues.append(
            PaceIssue(
                severity="warn",
                category="weak_hook",
                message="章末钩子较弱",
                suggestion=f"结尾改为危机、反转或信息差：{chapter_card.hook}",
                span_hint=plain[-80:],
            )
        )

    expected_shuang = max(1, length // 1200) if config.pace == "fast" else max(0, length // 1800)
    if expected_shuang and shuang_hits < expected_shuang:
        issues.append(
            PaceIssue(
                severity="warn",
                category="low_shuangdian_density",
                message=f"爽点信号偏少，检测到 {shuang_hits} 处，期望至少 {expected_shuang} 处",
                suggestion=f"补强本章爽点：{chapter_card.shuangdian or '按配置兑现收益'}",
            )
        )

    if env_ratio > config.environment_ratio + 0.08:
        issues.append(
            PaceIssue(
                severity="warn",
                category="environment_overflow",
                message=f"环境描写信号偏高，约 {round(env_ratio * 100)}%",
                suggestion="压缩景物句，把空间描写改成动作、冲突或信息增量",
            )
        )

    if inner_ratio > config.inner_monologue_ratio + 0.1:
        issues.append(
            PaceIssue(
                severity="warn",
                category="inner_monologue_overflow",
                message=f"心理/回忆描写信号偏高，约 {round(inner_ratio * 100)}%",
                suggestion="把心理独白压缩为动作选择或对白交锋",
            )
        )

    if config.pace == "fast" and flat_len > 800 and not slow_brake:
        issues.append(
            PaceIssue(
                severity="warn",
                category="emotional_flatline",
                message=f"最长连续弱推进段约 {flat_len} 字",
                suggestion="每 500-800 字加入一次新信息、冲突升级或收益兑现",
            )
        )

    for item in chapter_card.forbidden:
        if item and item in plain:
            issues.append(
                PaceIssue(
                    severity="warn",
                    category="forbidden_hit",
                    message=f"正文疑似出现禁用项：{item}",
                    suggestion=f"删除或压缩「{item}」相关内容，并改为服务剧情推进",
                )
            )

    tags = set(chapter_card.rule_tags)
    if "twist_due" in tags and hook_hits < 1:
        issues.append(
            PaceIssue(
                severity="block",
                category="missing_twist",
                message="本章处于反转周期，但未检测到反转/强钩子信号",
                suggestion="加入真相揭示、立场反转、信息差爆发或局势逆转",
            )
        )
    if "stage_climax_due" in tags and conflict_hits < 2 and not slow_brake:
        issues.append(
            PaceIssue(
                severity="warn",
                category="missing_stage_climax",
                message="本章处于阶段小高潮周期，冲突强度不足",
                suggestion="提高赌注，安排地位逆转、真相揭露、关系破裂或强对峙",
            )
        )
    if "shuangdian_due" in tags and shuang_hits < 1 and not slow_brake:
        issues.append(
            PaceIssue(
                severity="warn",
                category="missing_cycle_shuangdian",
                message="本章处于爽点周期，但爽点兑现不足",
                suggestion=f"补足爽点兑现：{chapter_card.shuangdian or '收益兑现'}",
            )
        )

    metrics = PaceMetrics(
        word_count=length,
        action_hits=action_hits,
        conflict_hits=conflict_hits,
        hook_hits=hook_hits,
        shuangdian_hits=shuang_hits,
        dialogue_ratio=round(dialogue_ratio, 3),
        environment_ratio=round(env_ratio, 3),
        inner_monologue_ratio=round(inner_ratio, 3),
        longest_flat_segment=flat_len,
        rule_score=_score_issues(issues),
    )
    return issues, metrics


def has_blocking_issue(issues: list[PaceIssue]) -> bool:
    return any(issue.severity == "block" for issue in issues)


def _count_patterns(text: str, patterns: list[str]) -> int:
    return sum(len(re.findall(p, text)) for p in patterns if p)


def _pattern_ratio(text: str, patterns: list[str]) -> float:
    if not text:
        return 0.0
    sentences = [s for s in re.split(r"[。！？!?；;\n]+", text) if s.strip()]
    if not sentences:
        return 0.0
    hit = sum(1 for s in sentences if any(re.search(p, s) for p in patterns))
    return hit / len(sentences)


def _dialogue_ratio(text: str) -> float:
    if not text:
        return 0.0
    dialogue = sum(len(m.group(0)) for m in re.finditer(r"“[^”]{1,160}”|\"[^\"]{1,160}\"", text))
    return min(1.0, dialogue / max(len(text), 1))


def _longest_flat_segment(text: str) -> int:
    paragraphs = [p.strip() for p in re.split(r"\n+", text) if p.strip()]
    max_flat = 0
    current = 0
    for paragraph in paragraphs:
        has_motion = (
            _count_patterns(paragraph, ACTION_PATTERNS) > 0
            or _count_patterns(paragraph, CONFLICT_PATTERNS) > 0
            or _count_patterns(paragraph, HOOK_PATTERNS) > 0
        )
        if has_motion:
            current = 0
        else:
            current += len(paragraph)
            max_flat = max(max_flat, current)
    return max_flat


def _score_issues(issues: list[PaceIssue]) -> float:
    score = 100.0
    for issue in issues:
        if issue.severity == "block":
            score -= 25
        elif issue.severity == "warn":
            score -= 10
        else:
            score -= 3
    return max(0.0, round(score, 1))
