from enum import StrEnum


class TaskType(StrEnum):
    OUTLINE_EXPAND = "outline_expand"
    CHAPTER_GENERATE = "chapter_generate"
    CONSISTENCY_CHECK = "consistency_check"
    POLISH_L1 = "polish_l1"
    POLISH_L2 = "polish_l2"
    POLISH_L3 = "polish_l3"
    POLISH_L4 = "polish_l4"
    QUALITY_EVAL = "quality_eval"
    TRAINING_DATA_GEN = "training_data_gen"
    STYLE_EXTRACT = "style_extract"
    WORLD_GENERATE = "world_generate"
    NARRATIVE_LOGIC_STUDY = "narrative_logic_study"
    CHARACTER_GENERATE = "character_generate"
    CHARACTER_GRAPH = "character_graph"
    CONFLICT_IDEAS = "conflict_ideas"
    GENRE_SUGGEST = "genre_suggest"
    TITLE_SUGGEST = "title_suggest"
    CHAPTER_PEER_REVIEW = "chapter_peer_review"
    OUTLINE_PEER_REVIEW = "outline_peer_review"


class QualityDimension(StrEnum):
    SHUANGDIAN_DENSITY = "shuangdian_density"
    EMOTION_CURVE = "emotion_curve"
    CHARACTER_CONSISTENCY = "character_consistency"
    DIALOGUE_EFFECTIVENESS = "dialogue_effectiveness"
    CONFLICT_DESCRIPTION = "conflict_description"
    ENDING_HOOK = "ending_hook"
    STYLE_UNITY = "style_unity"


class ChapterStatus(StrEnum):
    DRAFT = "draft"
    GENERATED = "generated"
    PUBLISHED = "published"


class ForeshadowingStatus(StrEnum):
    OPEN = "open"
    RESOLVED = "resolved"


class FeedbackRating(StrEnum):
    EXCELLENT = "excellent"
    FLAT = "flat"
    OOC = "ooc"
    PACING_SLOW = "pacing_slow"
    OTHER = "other"


class PolishLevel(StrEnum):
    L1 = "l1"
    L2 = "l2"
    L3 = "l3"
    L4 = "l4"
