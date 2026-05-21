from __future__ import annotations

import re
from typing import Any

from app.models import Book, Chapter
from webnovel_shared.schemas import ChapterCard, NovelConfig

NOVEL_CONFIG_KEY = "novel_config"
RULE_ENGINE_VERSION = "v2"

DEFAULT_FORBIDDEN = [
    "长篇景物描写",
    "连续回忆",
    "无冲突日常",
    "无意义情绪铺垫",
    "平淡章节结尾",
]

DEFAULT_HOOK_TYPES = ["危机", "反转", "信息差", "新秘密", "阴谋揭露"]

PLATFORM_RULES: dict[str, dict[str, Any]] = {
    "番茄": {
        "pace": "fast",
        "chapter_words": 2000,
        "hook_density": 0.9,
        "rhythm_rules": [
            "每章至少一次剧情推进",
            "每章至少一次冲突或悬念",
            "每3章至少一次爽点兑现",
            "每5章至少一次阶段小高潮",
            "单事件拖延不得超过2章",
        ],
    },
    "七猫": {
        "pace": "fast",
        "chapter_words": 2200,
        "hook_density": 0.86,
        "rhythm_rules": [
            "每章必须有明确冲突或利益变化",
            "每2章至少一次矛盾升级",
            "每章结尾保留追读钩子",
        ],
    },
    "起点": {
        "pace": "medium",
        "chapter_words": 3000,
        "hook_density": 0.72,
        "rhythm_rules": [
            "每章必须提供信息增量或成长反馈",
            "每5章必须推进主线目标",
            "允许世界观展开，但必须服务后续冲突",
        ],
    },
}

GENRE_RULES: list[tuple[tuple[str, ...], dict[str, Any]]] = [
    (
        ("宅斗", "宫斗", "古言", "女频", "重生", "复仇"),
        {
            "style": "爽文",
            "plot_drive": ["利益冲突", "身份压制", "情绪反杀"],
            "shuangdian": ["打脸", "身份压制逆转", "情绪反杀", "偏爱反馈"],
            "dialogue_ratio": 0.6,
            "environment_ratio": 0.05,
            "inner_monologue_ratio": 0.15,
            "conflict_ratio": 0.72,
            "hook_density": 0.9,
            "rhythm_rules": [
                "开篇3段内进入压迫、对峙或信息差",
                "每章必须让女主获得一个情绪或利益收益",
                "每3章至少一次打脸、反杀或身份压制逆转",
            ],
        },
    ),
    (
        ("玄幻", "仙侠", "修真", "男频"),
        {
            "style": "升级爽文",
            "plot_drive": ["升级成长", "境界突破", "战斗反馈", "世界扩张"],
            "shuangdian": ["升级", "越级战斗", "收服势力", "获得宝物"],
            "dialogue_ratio": 0.42,
            "environment_ratio": 0.12,
            "inner_monologue_ratio": 0.14,
            "conflict_ratio": 0.68,
            "hook_density": 0.8,
            "rhythm_rules": [
                "每章必须有修炼、战斗、资源或势力层面的进展",
                "每3章至少一次力量反馈或战斗压迫",
                "每5章至少一次境界、宝物、地图或敌人层级变化",
            ],
        },
    ),
    (
        ("无限流", "副本"),
        {
            "style": "高压悬念爽文",
            "plot_drive": ["生存压力", "副本规则", "信息差", "悬念推进"],
            "shuangdian": ["破解规则", "反向利用副本", "绝境翻盘"],
            "dialogue_ratio": 0.45,
            "environment_ratio": 0.1,
            "inner_monologue_ratio": 0.12,
            "conflict_ratio": 0.75,
            "hook_density": 0.92,
            "rhythm_rules": [
                "每章必须揭示或利用一条副本规则",
                "每章保留生存压力，禁止安全日常",
                "每3章至少一次规则反转或绝境翻盘",
            ],
        },
    ),
    (
        ("悬疑", "推理"),
        {
            "style": "悬念推理",
            "plot_drive": ["信息控制", "伏笔埋设", "推理链条"],
            "shuangdian": ["线索揭示", "推理闭环", "真相反转"],
            "dialogue_ratio": 0.45,
            "environment_ratio": 0.1,
            "inner_monologue_ratio": 0.18,
            "conflict_ratio": 0.55,
            "hook_density": 0.88,
            "rhythm_rules": [
                "每章必须新增线索、误导或嫌疑变化",
                "每3章至少一次推理阶段性闭环",
                "章末钩子优先使用新证据、反证或身份疑点",
            ],
        },
    ),
    (
        ("轻小说", "日常"),
        {
            "style": "角色互动",
            "pace": "medium",
            "plot_drive": ["人设互动", "日常事件", "梗密度", "角色魅力"],
            "shuangdian": ["角色反差", "互动笑点", "关系推进"],
            "dialogue_ratio": 0.62,
            "environment_ratio": 0.08,
            "inner_monologue_ratio": 0.16,
            "conflict_ratio": 0.42,
            "hook_density": 0.65,
            "rhythm_rules": [
                "每章必须推进角色关系或人设魅力",
                "冲突可轻但不能无事件",
                "结尾使用互动余韵、误会或新日常目标承接下一章",
            ],
        },
    ),
    (
        ("都市", "神豪", "娱乐"),
        {
            "style": "都市爽文",
            "plot_drive": ["资源获取", "身份反差", "人脉扩张", "现实压迫反击"],
            "shuangdian": ["身份揭示", "财富反馈", "当众打脸", "资源碾压"],
            "dialogue_ratio": 0.55,
            "environment_ratio": 0.07,
            "inner_monologue_ratio": 0.13,
            "conflict_ratio": 0.62,
            "hook_density": 0.82,
            "rhythm_rules": [
                "每章必须出现现实利益变化",
                "每3章至少一次身份反差或资源兑现",
                "禁止长篇职场/生活流水账",
            ],
        },
    ),
]


def build_default_novel_config(book: Book) -> NovelConfig:
    genre_blob = (
        f"{getattr(book, 'genre', '') or ''} "
        f"{getattr(book, 'logline', '') or ''} "
        f"{getattr(book, 'title', '') or ''}"
    )
    platform_patch = PLATFORM_RULES["番茄"]
    data: dict[str, Any] = {
        "novel_type": getattr(book, "genre", "") or "网文",
        "platform": "番茄",
        "pace": platform_patch["pace"],
        "style": "爽文",
        "emotion_density": 0.65,
        "dialogue_ratio": 0.55,
        "environment_ratio": 0.08,
        "inner_monologue_ratio": 0.18,
        "conflict_ratio": 0.65,
        "hook_density": platform_patch["hook_density"],
        "twist_frequency": 3,
        "chapter_words": platform_patch["chapter_words"],
        "plot_drive": ["利益冲突", "行动推进", "信息增量"],
        "forbidden": list(DEFAULT_FORBIDDEN),
        "shuangdian": ["打脸", "反转", "收益兑现"],
        "hook_types": list(DEFAULT_HOOK_TYPES),
        "rhythm_rules": list(platform_patch["rhythm_rules"]),
        "version": RULE_ENGINE_VERSION,
    }
    from app.rules.catalog import apply_pack_config_patch

    data = apply_pack_config_patch(data, book)
    data.pop("_diagnosis_pack_id", None)
    data.pop("_diagnosis_pack_label", None)
    if not any(k in genre_blob for k in ("玄幻", "仙侠", "悬疑", "都市", "轻小说", "女", "男", "科幻")):
        for keys, patch in GENRE_RULES:
            if any(k in genre_blob for k in keys):
                for k, v in patch.items():
                    if k not in data or k in ("rhythm_rules", "plot_drive", "shuangdian"):
                        if isinstance(v, list) and isinstance(data.get(k), list):
                            data[k] = list(dict.fromkeys(list(data[k]) + list(v)))
                        else:
                            data[k] = v
                break
    return normalize_novel_config(data, book=book)


def get_novel_config(book: Book) -> NovelConfig:
    meta = book.metadata_ or {}
    raw = meta.get(NOVEL_CONFIG_KEY)
    if isinstance(raw, dict):
        return normalize_novel_config(raw, book=book)
    return build_default_novel_config(book)


def save_novel_config(book: Book, config: NovelConfig | dict[str, Any]) -> NovelConfig:
    normalized = normalize_novel_config(config, book=book)
    meta = dict(book.metadata_ or {})
    meta[NOVEL_CONFIG_KEY] = normalized.model_dump()
    book.metadata_ = meta
    return normalized


def auto_build_and_save_novel_config(book: Book) -> NovelConfig:
    return save_novel_config(book, build_default_novel_config(book))


def normalize_novel_config(
    raw: NovelConfig | dict[str, Any] | None,
    *,
    book: Book | None = None,
) -> NovelConfig:
    base = raw.model_dump() if isinstance(raw, NovelConfig) else dict(raw or {})
    if book:
        base.setdefault("novel_type", book.genre or "网文")
    platform = str(base.get("platform") or "番茄")
    platform_patch = PLATFORM_RULES.get(platform)
    if platform_patch:
        for key in ("pace", "chapter_words", "hook_density"):
            base.setdefault(key, platform_patch[key])
        if not isinstance(base.get("rhythm_rules"), list) or not base.get("rhythm_rules"):
            base["rhythm_rules"] = list(platform_patch["rhythm_rules"])
    for key, value in {
        "forbidden": DEFAULT_FORBIDDEN,
        "hook_types": DEFAULT_HOOK_TYPES,
        "plot_drive": ["行动推进", "信息增量"],
        "shuangdian": ["反转", "收益兑现"],
        "rhythm_rules": ["每章必须推进剧情", "每章结尾必须有钩子"],
    }.items():
        if not isinstance(base.get(key), list) or not base.get(key):
            base[key] = list(value)
    base["version"] = RULE_ENGINE_VERSION
    config = NovelConfig.model_validate(base)
    if config.pace not in {"fast", "medium", "slow"}:
        config.pace = "fast"
    return config


def build_chapter_card(
    book: Book,
    chapter: Chapter,
    outline: dict[str, Any] | None = None,
    config: NovelConfig | None = None,
) -> ChapterCard:
    cfg = config or get_novel_config(book)
    snap = dict(outline or chapter.outline_snapshot or {})
    existing = snap.get("chapter_card")
    if isinstance(existing, dict):
        card = ChapterCard.model_validate(existing)
    else:
        card = ChapterCard()

    core_events = _clean_list(snap.get("core_events"))[:6]
    shuangdian = str(snap.get("shuangdian_type") or card.shuangdian or "").strip()
    if not shuangdian and cfg.shuangdian:
        shuangdian = cfg.shuangdian[(chapter.order_index - 1) % len(cfg.shuangdian)]

    card.core_events = core_events
    card.core_event = card.core_event or (core_events[0] if core_events else _fallback_core_event(book, chapter))
    card.conflict = str(snap.get("conflict") or card.conflict or _fallback_conflict(cfg)).strip()
    card.shuangdian = shuangdian
    card.gain = str(snap.get("gain") or card.gain or _fallback_gain(cfg)).strip()
    card.hook = str(snap.get("hook") or card.hook or _fallback_hook(cfg, chapter)).strip()
    card.forbidden = _merge_unique(_clean_list(snap.get("forbidden")), cfg.forbidden)[:8]
    tags = _clean_list(snap.get("rule_tags"))
    if chapter.order_index % max(cfg.twist_frequency, 1) == 0:
        tags.append("twist_due")
    if chapter.order_index % 5 == 0:
        tags.append("stage_climax_due")
    if chapter.order_index % 3 == 0:
        tags.append("shuangdian_due")
    card.rule_tags = _merge_unique(tags, [cfg.pace, cfg.platform])
    return card


def enrich_outline_with_chapter_card(
    book: Book,
    chapter: Chapter,
    outline: dict[str, Any],
    config: NovelConfig | None = None,
) -> dict[str, Any]:
    card = build_chapter_card(book, chapter, outline, config=config)
    enriched = dict(outline)
    enriched.update(
        {
            "conflict": card.conflict,
            "gain": card.gain,
            "hook": card.hook,
            "forbidden": card.forbidden,
            "rule_tags": card.rule_tags,
            "chapter_card": card.model_dump(),
        }
    )
    return enriched


def format_rule_prompt_block(config: NovelConfig, card: ChapterCard) -> str:
    return "\n".join(
        [
            "## Novel Rule Engine（最高优先级）",
            f"- 小说类型：{config.novel_type}",
            f"- 平台/节奏：{config.platform} / {config.pace}",
            f"- 风格：{config.style}",
            f"- 目标字数：约 {config.chapter_words} 字",
            f"- 比例约束：对话约{_pct(config.dialogue_ratio)}；环境描写不超过{_pct(config.environment_ratio)}；心理独白不超过{_pct(config.inner_monologue_ratio)}；冲突密度目标{_pct(config.conflict_ratio)}",
            f"- 剧情驱动：{'、'.join(config.plot_drive)}",
            f"- 爽点模型：{'、'.join(config.shuangdian)}",
            f"- 钩子类型：{'、'.join(config.hook_types)}",
            f"- 节奏规则：{'；'.join(config.rhythm_rules)}",
            f"- 禁止：{'、'.join(config.forbidden)}",
            "",
            "## Chapter Card（本章必须兑现）",
            f"- 核心事件：{card.core_event}",
            f"- 冲突：{card.conflict}",
            f"- 爽点：{card.shuangdian or '按题材模型兑现小爽点'}",
            f"- 收益：{card.gain}",
            f"- 结尾钩子：{card.hook}",
            f"- 规则标签：{'、'.join(card.rule_tags)}",
            f"- 本章禁止：{'、'.join(card.forbidden)}",
            "",
            "规则：描写必须服务推进；若正文与章节卡冲突，以章节卡为准。",
        ]
    )


def format_novel_config_summary(config: NovelConfig) -> str:
    return "\n".join(
        [
            f"小说类型：{config.novel_type}",
            f"平台/节奏：{config.platform}/{config.pace}",
            f"风格：{config.style}",
            f"核心驱动：{'、'.join(config.plot_drive)}",
            f"爽点模型：{'、'.join(config.shuangdian)}",
            f"钩子模型：{'、'.join(config.hook_types)}",
            f"节奏规则：{'；'.join(config.rhythm_rules)}",
            f"禁止项：{'、'.join(config.forbidden)}",
        ]
    )


def _clean_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _merge_unique(*items: list[str]) -> list[str]:
    seen: set[str] = set()
    merged: list[str] = []
    for group in items:
        for item in group:
            if item and item not in seen:
                seen.add(item)
                merged.append(item)
    return merged


def _fallback_core_event(book: Book, chapter: Chapter) -> str:
    title = chapter.title or f"第{chapter.order_index}章"
    logline = re.sub(r"\s+", "", book.logline or "")
    return f"{title}必须推进主线：{logline[:40] or '落实本章核心事件'}"


def _fallback_conflict(config: NovelConfig) -> str:
    drive = config.plot_drive[0] if config.plot_drive else "利益冲突"
    return f"围绕{drive}制造正面阻力或信息差"


def _fallback_gain(config: NovelConfig) -> str:
    drive = config.plot_drive[-1] if config.plot_drive else "信息增量"
    return f"主角获得明确{drive}或局势优势"


def _fallback_hook(config: NovelConfig, chapter: Chapter) -> str:
    hook = config.hook_types[(chapter.order_index - 1) % len(config.hook_types)] if config.hook_types else "新危机"
    return f"以{hook}收束，迫使读者追下一章"


def _pct(value: float) -> str:
    return f"{round(value * 100)}%"
