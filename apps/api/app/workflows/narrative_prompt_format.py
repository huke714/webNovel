"""Compact narrative context formatters for chapter generation prompts."""

from __future__ import annotations

from typing import Any


def _open_foreshadow_items(fs: dict[str, Any]) -> list[dict[str, Any]]:
    """Resolve open foreshadowings from graph shape (open / nodes with status=open)."""
    open_items = fs.get("open") or fs.get("open_foreshadowings") or []
    if open_items:
        return [i for i in open_items if isinstance(i, dict)]
    return [
        n
        for n in (fs.get("nodes") or [])
        if isinstance(n, dict) and n.get("status") == "open"
    ]


def format_for_prompt(state_data: dict[str, Any] | None) -> str:
    """Compact natural-language runtime summary for chapter prompts (no raw JSON dump)."""
    data = state_data or {}
    book = data.get("book") or {}
    chapter = data.get("chapter") or {}
    lines = [
        f"【全书】{book.get('title') or '未命名'} · {book.get('genre') or ''} · 目标字数 {book.get('target_words') or 0}",
        f"【本章】第 {chapter.get('order_index') or 0} 章 · {chapter.get('title') or '未定标题'}",
    ]
    protagonist = book.get("protagonist_name") or ""
    if protagonist:
        lines.append(f"【主角锁定】{protagonist}")

    world = data.get("world") or {}
    if world.get("era_background") or world.get("key_rules"):
        rules = "；".join(str(r) for r in (world.get("key_rules") or [])[:4])
        forbidden = "；".join(str(r) for r in (world.get("forbidden_breaks") or [])[:3])
        lines.append(f"【世界】{world.get('era_background') or ''}")
        if rules:
            lines.append(f"  规则：{rules}")
        if forbidden:
            lines.append(f"  禁止突破：{forbidden}")

    timeline = data.get("timeline") or {}
    locations = timeline.get("character_locations") or {}
    if locations:
        loc_lines = [f"  - {name}：{loc}" for name, loc in list(locations.items())[:8]]
        lines.append("【人物位置】\n" + "\n".join(loc_lines))

    characters = data.get("characters") or []
    if characters:
        lines.append("【人物状态】")
        for c in characters[:12]:
            latest = c.get("latest_state") or {}
            mood = latest.get("mood") or latest.get("emotion") or ""
            goal = latest.get("goal") or latest.get("current_goal") or ""
            extra = " · ".join(x for x in [f"情绪={mood}" if mood else "", f"目标={goal}" if goal else ""] if x)
            lines.append(f"  - {c.get('name') or '?'}：{extra or '（见状态机）'}")

    relationships = data.get("relationships") or []
    if relationships:
        rel_bits = []
        for rel in relationships[:6]:
            rel_bits.append(
                f"{rel.get('source') or '?'}→{rel.get('target') or '?'}："
                f"{rel.get('relation_type') or rel.get('type') or '关系'}"
            )
        lines.append("【关系】 " + "；".join(rel_bits))

    arcs = data.get("arcs") or []
    if arcs:
        arc_bits = []
        for arc in arcs[:4]:
            arc_bits.append(
                f"{arc.get('name') or arc.get('arc_id') or '弧'}："
                f"进度 {arc.get('progress') or arc.get('status') or '进行中'}"
            )
        lines.append("【故事弧】 " + "；".join(arc_bits))

    arc_recs = data.get("arc_recommendations") or []
    if arc_recs:
        lines.append(
            "【弧推荐】 "
            + "；".join(
                f"{r.get('arc_name') or r.get('name') or '弧'}：{r.get('action') or r.get('hint') or ''}"
                for r in arc_recs[:4]
            )
        )

    fs = data.get("foreshadow_graph") or {}
    open_items = _open_foreshadow_items(fs)
    if open_items:
        lines.append(
            "【开放伏笔】 "
            + "；".join(
                f"{item.get('id') or ''}:{(item.get('description') or item.get('desc') or '')[:40]}"
                for item in open_items[:6]
                if isinstance(item, dict)
            )
        )

    replay = data.get("replay") or {}
    if replay.get("active_event_count"):
        lines.append(
            f"【事件回放】已应用 {replay.get('active_event_count')} 条突变事件（至第 {replay.get('through_order') or 0} 章）"
        )
    return "\n".join(lines)[:12000]


def _format_scene_plan_compact(plan_data: dict[str, Any]) -> str:
    scenes = plan_data.get("scenes") or []
    if not scenes:
        return "（无场景计划，请按章卡核心事件分场写作）"
    lines = [f"共 {len(scenes)} 场，须按顺序写完："]
    for scene in scenes:
        sid = scene.get("scene_id") or "?"
        loc = scene.get("location") or "未定"
        goal = scene.get("goal") or ""
        conflict = scene.get("conflict") or ""
        participants = "、".join(scene.get("participants") or [])
        emotion = scene.get("emotion_peak") or ""
        lines.append(
            f"- [{sid}] 地点={loc} | 在场={participants or '见章卡'} | "
            f"目标={goal} | 冲突={conflict} | 情绪峰值={emotion}"
        )
    warnings = plan_data.get("warnings") or []
    if warnings:
        lines.append("⚠ " + "；".join(str(w) for w in warnings[:3]))
    return "\n".join(lines)[:8000]


def _format_beat_plan_compact(plan_data: dict[str, Any]) -> str:
    beats = plan_data.get("beats") or []
    if not beats:
        return "（无节拍计划，每场至少 2 个连续动作节拍）"
    lines = [f"共 {len(beats)} 拍，须形成动作链："]
    for beat in beats:
        idx = beat.get("index") or "?"
        sid = beat.get("scene_id") or "?"
        text = beat.get("beat") or beat.get("action") or ""
        outcome = beat.get("outcome") or beat.get("expected_outcome") or ""
        lines.append(f"- #{idx} [{sid}] {text}" + (f" → {outcome}" if outcome else ""))
    return "\n".join(lines)[:8000]


def _format_gate_compact(report_data: dict[str, Any]) -> str:
    status = report_data.get("status") or ("passed" if report_data.get("passed") else "unknown")
    issues = report_data.get("issues") or []
    lines = [f"Gate 状态：{status}"]
    for issue in issues[:8]:
        sev = issue.get("severity") or "info"
        cat = issue.get("category") or issue.get("rule_id") or "issue"
        msg = issue.get("message") or ""
        lines.append(f"- [{sev}] {cat}：{msg}")
    if not issues:
        lines.append("- 无阻断项，可按 Scene/Beat 计划生成")
    return "\n".join(lines)[:4000]


def _format_arc_recommendations(runtime_state: dict[str, Any]) -> str:
    recs = runtime_state.get("arc_recommendations") or []
    if not recs:
        return "（暂无弧节奏推荐）"
    return "；".join(
        f"{r.get('arc_name') or r.get('name') or '弧'}：{r.get('action') or r.get('hint') or r.get('reason') or ''}"
        for r in recs[:6]
    )[:3000]


def _format_foreshadow_recommendations(runtime_state: dict[str, Any]) -> str:
    fs = runtime_state.get("foreshadow_graph") or {}
    recs = fs.get("recommendations") or []
    if not recs:
        open_items = _open_foreshadow_items(fs)
        if open_items:
            return "；".join(
                f"ID={item.get('id') or ''}：{(item.get('description') or item.get('desc') or '')[:50]}"
                for item in open_items[:6]
                if isinstance(item, dict)
            )[:3000]
        return "（暂无伏笔推荐）"
    return "；".join(
        f"ID={r.get('id') or r.get('foreshadow_id') or ''}：{r.get('action') or r.get('hint') or r.get('reason') or ''}"
        for r in recs[:8]
    )[:3000]


def collect_injected_foreshadowing(
    runtime_state: dict[str, Any],
    critical_foreshadowings: list[dict[str, Any]] | None = None,
) -> list[dict[str, str]]:
    """IDs and descriptions injected into the generation prompt for audit."""
    seen: set[str] = set()
    out: list[dict[str, str]] = []

    def _add(fid: str, desc: str, source: str) -> None:
        if not fid or fid in seen:
            return
        seen.add(fid)
        out.append({"id": fid, "description": desc[:200], "source": source})

    for item in critical_foreshadowings or []:
        _add(str(item.get("id") or ""), str(item.get("description") or ""), "memory_critical")

    fs = runtime_state.get("foreshadow_graph") or {}
    for item in fs.get("recommendations") or []:
        if isinstance(item, dict):
            _add(
                str(item.get("id") or item.get("foreshadow_id") or ""),
                str(item.get("description") or item.get("desc") or item.get("hint") or ""),
                "nse_recommendation",
            )
    for item in _open_foreshadow_items(fs):
        _add(
            str(item.get("id") or item.get("foreshadowing_id") or ""),
            str(item.get("description") or item.get("desc") or ""),
            "nse_open",
        )
    for item in fs.get("nodes") or []:
        if isinstance(item, dict) and item.get("status") == "open":
            _add(
                str(item.get("id") or ""),
                str(item.get("description") or item.get("desc") or ""),
                "nse_node_open",
            )
    return out


def build_compact_narrative_context(
    *,
    runtime_state: dict[str, Any],
    scene_plan_data: dict[str, Any],
    beat_plan_data: dict[str, Any],
    gate_report_data: dict[str, Any],
) -> dict[str, str]:
    """Human-readable narrative blocks for chapter_generate.j2 (replaces raw JSON dumps)."""
    return {
        "runtime_state": format_for_prompt(runtime_state),
        "scene_plan": _format_scene_plan_compact(scene_plan_data),
        "beat_plan": _format_beat_plan_compact(beat_plan_data),
        "gate_report": _format_gate_compact(gate_report_data),
        "arc_recommendations": _format_arc_recommendations(runtime_state),
        "foreshadow_recommendations": _format_foreshadow_recommendations(runtime_state),
    }
