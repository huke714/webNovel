export type GenreItem = {
  label: string;
  description: string;
};

/** 与后端 webnovel_shared.genres.BOOK_GENRES 保持一致 */
export const BOOK_GENRES: GenreItem[] = [
  { label: "玄幻", description: "异世界/大陆、修炼升级、境界与势力争霸" },
  { label: "仙侠", description: "修仙问道、宗门江湖、法宝灵兽与因果天劫" },
  { label: "都市", description: "现代都市背景，职场/豪门/异能/重生等" },
  { label: "科幻", description: "未来科技、星际、机甲、末世变异等" },
  { label: "历史", description: "古代架空或真实朝代，权谋战争与家国" },
  { label: "言情", description: "情感为主线，甜宠、虐恋、成长治愈" },
  { label: "悬疑", description: "推理破案、惊悚秘密、反转与线索链" },
  { label: "游戏", description: "网游/全息/无限流副本，等级装备与团队" },
  { label: "武侠", description: "江湖门派、武功秘籍、侠义恩仇" },
  { label: "奇幻", description: "西式魔法、种族王国、冒险与史诗" },
  { label: "军事", description: "战争、特种兵、谍战与战略博弈" },
  { label: "体育", description: "竞技项目为中心，成长与赛事高潮" },
  { label: "轻小说", description: "二次元感、校园/日常/吐槽、节奏轻快" },
  { label: "现实", description: "贴近生活与人性，社会议题与群像" },
];

export type GenreSuggestResult = {
  recommended: string;
  candidates: { genre: string; reason: string; confidence: number }[];
};
