"""网文故事类型目录（供 UI 选择与 AI 推荐约束）."""

from __future__ import annotations

from typing import TypedDict


class GenreDef(TypedDict):
    label: str
    description: str


BOOK_GENRES: list[GenreDef] = [
    {"label": "玄幻", "description": "异世界/大陆、修炼升级、境界与势力争霸"},
    {"label": "仙侠", "description": "修仙问道、宗门江湖、法宝灵兽与因果天劫"},
    {"label": "都市", "description": "现代都市背景，职场/豪门/异能/重生等"},
    {"label": "科幻", "description": "未来科技、星际、机甲、末世变异等"},
    {"label": "历史", "description": "古代架空或真实朝代，权谋战争与家国"},
    {"label": "言情", "description": "情感为主线，甜宠、虐恋、成长治愈"},
    {"label": "悬疑", "description": "推理破案、惊悚秘密、反转与线索链"},
    {"label": "游戏", "description": "网游/全息/无限流副本，等级装备与团队"},
    {"label": "武侠", "description": "江湖门派、武功秘籍、侠义恩仇"},
    {"label": "奇幻", "description": "西式魔法、种族王国、冒险与史诗"},
    {"label": "军事", "description": "战争、特种兵、谍战与战略博弈"},
    {"label": "体育", "description": "竞技项目为中心，成长与赛事高潮"},
    {"label": "轻小说", "description": "二次元感、校园/日常/吐槽、节奏轻快"},
    {"label": "现实", "description": "贴近生活与人性，社会议题与群像"},
]

GENRE_LABELS: list[str] = [g["label"] for g in BOOK_GENRES]

_GENRE_PLAYBOOK: dict[str, str] = {
    "玄幻": (
        "升级与境界体系清晰；主线目标（复仇/登顶/守护）尽早确立；"
        "金手指不宜过早无敌；势力格局由小到大；每卷有明确阶段 Boss 与收获。"
    ),
    "仙侠": "因果与天道规则自洽；修炼资源有代价；宗门/散修身份驱动冲突；情感线与大道选择形成张力。",
    "都市": "现实规则+一条超规设定；阶层/资源/人脉冲突可感知；打脸节奏快；职业或身份标签清晰。",
    "科幻": "核心科技/世界观一条主规则；代价与限制明确；探索或生存压力递进；设定为情节服务。",
    "历史": "时代背景约束人物选择；权谋或战争有因果；小人物卷入大事件；细节考据服务于爽点。",
    "言情": "情感动机链完整；误会与和解有逻辑；配角推动关系转折；情绪曲线细腻。",
    "悬疑": "线索公平呈现；反转有伏笔；节奏张弛有度；真相与人物动机统一。",
    "游戏": "规则系统可读；副本/任务驱动成长；团队分工与装备收益可见；失败有代价。",
    "武侠": "江湖规矩与恩义；武功层次清晰；恩怨升级有台阶；侠义与人性两难。",
    "奇幻": "魔法/种族规则一致；冒险目标明确；阵营与预言服务于人物选择。",
    "军事": "战术与后勤可信；牺牲与胜利有重量；敌我动机不单薄。",
    "体育": "训练与比赛节奏交替；对手塑造立体；成长曲线可感。",
    "轻小说": "人设标签鲜明；吐槽与日常调剂；节奏轻快但不水。",
    "现实": "人物动机扎根生活细节；冲突来自处境而非硬造奇观。",
}

_DEFAULT_PLAYBOOK = (
    "尽早让读者在意主角（情感抓手清晰）；因果链驱动情节，爽点源于人物处境而非硬塞；"
    "伏笔早埋晚收；重行动与对话、轻辞藻堆砌；避免套路泛滥与为爽而爽。"
)

_ALIASES: dict[str, str] = {
    "xuanyuan": "玄幻",
    "xuanhuan": "玄幻",
    "fantasy": "奇幻",
    "romance": "言情",
    "mystery": "悬疑",
    "scifi": "科幻",
    "science fiction": "科幻",
    "urban": "都市",
    "wuxia": "武侠",
    "xianxia": "仙侠",
}


def normalize_genre(genre: str, *, default: str = "玄幻") -> str:
    """将用户输入/模型输出规范为目录中的类型名。"""
    raw = (genre or "").strip()
    if not raw:
        return default
    if raw in GENRE_LABELS:
        return raw
    lower = raw.lower()
    if lower in _ALIASES:
        return _ALIASES[lower]
    for label in GENRE_LABELS:
        if label in raw or raw in label:
            return label
    return raw


def genre_playbook(genre: str) -> str:
    g = normalize_genre(genre)
    for key, text in _GENRE_PLAYBOOK.items():
        if key in g:
            return text
    return _DEFAULT_PLAYBOOK


def genres_catalog_text() -> str:
    lines = []
    for g in BOOK_GENRES:
        lines.append(f"- {g['label']}：{g['description']}")
    return "\n".join(lines)
