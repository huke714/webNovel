from __future__ import annotations

from enum import Enum


class PromptTemplate(str, Enum):
    CHAPTER_GENERATE = "chapter_generate.j2"
    CHAPTER_GENERATE_SLOW = "chapter_generate_slow.j2"
    CHAPTER_OUTLINE_FROM_CONTENT = "chapter_outline_from_content.j2"
    CHAPTER_SUMMARY_FROM_CONTENT = "chapter_summary_from_content.j2"
    CHAPTER_PEER_REVIEW = "chapter_peer_review.j2"
    CHAPTER_PEER_REVIEW_SYNTHESIZE = "chapter_peer_review_synthesize.j2"
    CHAPTER_REGENERATE = "chapter_regenerate.j2"
    CHAPTER_SEGMENT = "chapter_segment.j2"
    CHAPTER_PLAN_CONTRACT = "chapter_plan_contract.j2"
    CHAPTER_PROSE = "chapter_prose.j2"
    CHAPTER_TITLE_FROM_CONTENT = "chapter_title_from_content.j2"
    CONSISTENCY_CHECK = "consistency_check.j2"
    CONSISTENCY_FIX = "consistency_fix.j2"
    DIAGNOSIS_FIX_LOCAL = "diagnosis_fix_local.j2"
    GENRE_SUGGEST = "genre_suggest.j2"
    NARRATIVE_LOGIC_STUDY = "narrative_logic_study.j2"
    OUTLINE_ARC_SPLIT = "outline_arc_split.j2"
    OUTLINE_FORESHADOWINGS = "outline_foreshadowings.j2"
    OUTLINE_GENERATE = "outline_generate.j2"
    OUTLINE_GENERATE_SUPPLEMENT = "outline_generate_supplement.j2"
    OUTLINE_PEER_REVIEW = "outline_peer_review.j2"
    OUTLINE_REVISE = "outline_revise.j2"
    OUTLINE_REVISE_TAIL = "outline_revise_tail.j2"
    PACE_FIX = "pace_fix.j2"
    SCENE_PLAN = "scene_plan.j2"
    BEAT_PLAN = "beat_plan.j2"
    STATE_VALIDATION = "state_validation.j2"
    STATE_MUTATION = "state_mutation.j2"
    FORESHADOW_RECOMMEND = "foreshadow_recommend.j2"
    POLISH = "polish.j2"
    QUALITY_EVAL = "quality_eval.j2"
    STYLE_EXTRACT = "style_extract.j2"
    TITLE_SUGGEST = "title_suggest.j2"
    TRAINING_DATA_GEN = "training_data_gen.j2"
    WORLD_GENERATE = "world_generate.j2"
    CHARACTER_GRAPH_UPDATE = "character_graph_update.j2"


KNOWN_PROMPT_TEMPLATES = frozenset(item.value for item in PromptTemplate)


def resolve_template_name(name: str | PromptTemplate) -> str:
    value = name.value if isinstance(name, PromptTemplate) else str(name)
    if value not in KNOWN_PROMPT_TEMPLATES:
        known = ", ".join(sorted(KNOWN_PROMPT_TEMPLATES))
        raise ValueError(f"未知模板名: {value}. 可用模板: {known}")
    return value
