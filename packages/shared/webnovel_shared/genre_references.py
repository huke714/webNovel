"""各类型赛道可参考的同类佳作（仅用于结构与情感逻辑借鉴，禁止抄袭剧情）."""

from __future__ import annotations

from typing import TypedDict

from webnovel_shared.genres import normalize_genre


class ReferenceWork(TypedDict):
    title: str
    focus: str


GENRE_REFERENCE_WORKS: dict[str, list[ReferenceWork]] = {
    "玄幻": [
        {"title": "斗破苍穹", "focus": "升级节奏、阶段 Boss 与爽点释放"},
        {"title": "遮天", "focus": "世界观铺陈、群像与情感重量"},
        {"title": "完美世界", "focus": "少年成长与因果升级链"},
        {"title": "大主宰", "focus": "学院/位面递进与目标驱动"},
    ],
    "仙侠": [
        {"title": "凡人修仙传", "focus": "慢热修炼、资源代价与心性"},
        {"title": "诛仙", "focus": "情感线与正魔抉择"},
        {"title": "一念永恒", "focus": "轻喜节奏中的修炼递进"},
        {"title": "雪中悍刀行", "focus": "江湖气与人物羁绊"},
    ],
    "都市": [
        {"title": "校花的贴身高手", "focus": "都市异能与人脉打脸节奏"},
        {"title": "重生之都市修仙", "focus": "重生信息差与阶层冲突"},
        {"title": "何以笙箫默", "focus": "都市情感张力与回忆线"},
        {"title": "都挺好", "focus": "家庭群像与现实情感逻辑"},
    ],
    "科幻": [
        {"title": "三体", "focus": "硬科幻悬念与文明尺度情感"},
        {"title": "吞噬星空", "focus": "星际升级与族群冲突"},
        {"title": "深空彼岸", "focus": "末世/星空压迫感递进"},
        {"title": "银河系漫游指南", "focus": "荒诞中的世界观规则（改编借鉴结构）"},
    ],
    "历史": [
        {"title": "赘婿", "focus": "穿越历史中的权谋与情感"},
        {"title": "明朝那些事儿", "focus": "历史叙事节奏与人物命运感"},
        {"title": "大秦帝国", "focus": "权谋升级与家国因果"},
    ],
    "言情": [
        {"title": "何以笙箫默", "focus": "都市言情误会与和解链"},
        {"title": "三生三世十里桃花", "focus": "仙侠言情轮回与执念"},
        {"title": "微微一笑很倾城", "focus": "甜宠节奏与身份反差"},
        {"title": "东宫", "focus": "虐恋情感抓手与记忆线"},
    ],
    "悬疑": [
        {"title": "盗墓笔记", "focus": "探险悬疑与兄弟情"},
        {"title": "心理罪", "focus": "推理链与人物创伤"},
        {"title": "长夜难明", "focus": "社会悬疑与信念感"},
        {"title": "白夜行", "focus": "双线叙事与情感底色（结构借鉴）"},
    ],
    "游戏": [
        {"title": "全职高手", "focus": "竞技成长与团队羁绊"},
        {"title": "惊悚乐园", "focus": "无限流规则与人性试验"},
        {"title": "全球高武", "focus": "游戏化升级与现实压迫"},
    ],
    "武侠": [
        {"title": "天龙八部", "focus": "群像恩怨与命运感（结构借鉴）"},
        {"title": "笑傲江湖", "focus": "江湖规矩与人性两难"},
        {"title": "雪中悍刀行", "focus": "庙堂江湖一体与情感逻辑"},
    ],
    "奇幻": [
        {"title": "诡秘之主", "focus": "克系世界观与序列升级"},
        {"title": "亵渎", "focus": "黑暗奇幻与信仰冲突"},
        {"title": "魔戒", "focus": "史诗旅程与牺牲主题（结构借鉴）"},
    ],
    "军事": [
        {"title": "亮剑", "focus": "战争人物与信念情感"},
        {"title": "狼牙", "focus": "特种兵任务节奏与战友情"},
    ],
    "体育": [
        {"title": "灌篮高手", "focus": "成长与团队情感（结构借鉴）"},
        {"title": "全职高手", "focus": "竞技心理与胜负节奏"},
    ],
    "轻小说": [
        {"title": "我的青春恋爱物语果然有问题", "focus": "日常对话与人物关系"},
        {"title": "凉宫春日的忧郁", "focus": "日常悬念与群像"},
    ],
    "现实": [
        {"title": "都挺好", "focus": "家庭现实冲突与和解"},
        {"title": "人世间", "focus": "时代群像与命运感"},
        {"title": "活着", "focus": "苦难叙事中的情感重量（结构借鉴）"},
    ],
}

_DEFAULT_REFERENCE: list[ReferenceWork] = [
    {"title": "经典长篇网文", "focus": "长线升级与情感抓手"},
    {"title": "现实题材名作", "focus": "人物动机与生活细节"},
]


def genre_reference_works(genre: str) -> list[ReferenceWork]:
    g = normalize_genre(genre)
    return list(GENRE_REFERENCE_WORKS.get(g, _DEFAULT_REFERENCE))


def format_reference_works_catalog(genre: str) -> str:
    g = normalize_genre(genre)
    works = genre_reference_works(genre)
    lines = [
        f"下列为「{g}」赛道常见可参考佳作，学习时须从中提炼**结构与情感逻辑**，"
        "不得照搬具体人名、情节或原文："
    ]
    for w in works:
        lines.append(f"- 《{w['title']}》：{w['focus']}")
    return "\n".join(lines)
