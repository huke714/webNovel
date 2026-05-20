"""人物关系图谱：从章节正文维护节点、边、历史与用户修正。"""

from __future__ import annotations

import json
import re
import uuid
from typing import Any

from pydantic import ValidationError
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Book,
    Chapter,
    Character,
    CharacterGraphCorrection,
    CharacterGraphSnapshot,
    User,
)
from app.services.book_export import html_to_plain
from app.services.character_roster import format_character_roster, get_protagonist_name
from app.services.novel_rule_engine import get_novel_config
from app.services.router_factory import get_model_router
from app.services.character_graph_rules import (
    edge_id as _edge_id,
    infer_relation_type,
    json_safe,
    normalize_string_list,
    relation_color,
    role_level_size,
    sanitize_graph_dict,
)
from app.services.text_escape import escape_fstring
from webnovel_model_router import ModelRouter
from webnovel_prompts import PromptTemplate, render_template
from webnovel_shared.constants import TaskType
from webnovel_shared.schemas import (
    CharacterGraphCorrectionCreate,
    CharacterGraphData,
    CharacterGraphEdge,
    CharacterGraphNode,
    RelationHistory,
    RelationHistoryEntry,
)

def _compact_graph_for_prompt(graph: CharacterGraphData | dict[str, Any], max_chars: int = 12000) -> str:
    if isinstance(graph, CharacterGraphData):
        payload = graph.model_dump()
    else:
        payload = graph
    slim = {
        "chapter": payload.get("chapter", 0),
        "nodes": [
            {
                "id": n.get("id"),
                "name": n.get("name"),
                "roleLevel": n.get("roleLevel"),
                "camp": n.get("camp"),
            }
            for n in (payload.get("nodes") or [])[:40]
        ],
        "edges": [
            {
                "source": e.get("source"),
                "target": e.get("target"),
                "relation": e.get("relation"),
                "strength": e.get("strength"),
            }
            for e in (payload.get("edges") or [])[:60]
        ],
        "relationHistories": (payload.get("relationHistories") or [])[:30],
    }
    text = json.dumps(slim, ensure_ascii=False)
    return text[:max_chars]


def build_seed_graph(
    book: Book,
    characters: list[Character],
    *,
    chapter_order: int = 0,
) -> CharacterGraphData:
    protagonist = get_protagonist_name(book, characters)
    name_to_id = {c.name: str(c.id) for c in characters}
    nodes: list[CharacterGraphNode] = []
    edges: list[CharacterGraphEdge] = []
    histories: list[RelationHistory] = []

    for c in characters:
        is_protagonist = c.name == protagonist
        role = "主角" if is_protagonist else "重要配角"
        nodes.append(
            CharacterGraphNode(
                id=str(c.id),
                name=c.name,
                character_id=c.id,
                identity=(c.goals or "")[:80],
                roleLevel=role,
                size=role_level_size(role),
                color="#c9a227" if is_protagonist else "#5B8FF9",
                firstAppear=chapter_order or 1,
                lastAppear=chapter_order or 1,
            )
        )
        for rel in c.relations or []:
            if not isinstance(rel, dict):
                continue
            target_name = (rel.get("target") or rel.get("name") or "").strip()
            relation = (rel.get("relation") or rel.get("type") or "相关").strip()
            if not target_name:
                continue
            source_id = str(c.id)
            target_id = name_to_id.get(target_name, target_name)
            rtype = infer_relation_type(relation)
            edges.append(
                CharacterGraphEdge(
                    id=_edge_id(source_id, target_id, relation),
                    source=source_id,
                    target=target_id,
                    relation=relation,
                    relationType=rtype,
                    strength=5,
                    color=relation_color(rtype),
                )
            )
            histories.append(
                RelationHistory(
                    source=source_id,
                    target=target_id,
                    currentRelation=relation,
                    history=[
                        RelationHistoryEntry(
                            chapter=chapter_order or 1,
                            relation=relation,
                            strength=5,
                            reason="人物表初始关系",
                        )
                    ],
                )
            )

    novel_cfg = get_novel_config(book)
    graph = CharacterGraphData(
        chapter=chapter_order,
        novelType=novel_cfg.novel_type or book.genre or "",
        nodes=nodes,
        edges=edges,
        relationHistories=histories,
    )
    return enrich_visual_exports(graph)


def graph_to_storable_dict(graph: CharacterGraphData) -> dict[str, Any]:
    """转为可写入 JSONB 的 dict（UUID 等须为字符串）。"""
    try:
        payload = graph.model_dump(mode="json")
    except TypeError:
        payload = graph.model_dump()
    return json_safe(payload)


def coerce_character_graph_data(data: dict[str, Any]) -> CharacterGraphData:
    """校验并补全图谱数据，兼容历史快照中的非标准字段。"""
    return enrich_visual_exports(CharacterGraphData.model_validate(sanitize_graph_dict(data)))


def enrich_visual_exports(graph: CharacterGraphData) -> CharacterGraphData:
    """补全颜色、size、可视化导出格式。"""
    node_by_id = {n.id: n for n in graph.nodes}
    for edge in graph.edges:
        if not edge.relationType or edge.relationType == "unknown":
            edge.relationType = infer_relation_type(edge.relation)
        if not edge.color or edge.color == "#8c8c8c":
            edge.color = relation_color(edge.relationType)
        edge.strength = max(1, min(10, int(edge.strength or 5)))
        if not edge.id:
            edge.id = _edge_id(edge.source, edge.target, edge.relation)

    for node in graph.nodes:
        if not node.size:
            node.size = role_level_size(node.roleLevel)
        if not node.color:
            node.color = "#5B8FF9"

    graph.mermaid = build_mermaid(graph)
    graph.echarts = build_echarts(graph)
    graph.reactFlow = build_react_flow(graph)
    graph.cytoscape = build_cytoscape(graph)
    if not graph.layoutSuggestion:
        graph.layoutSuggestion = {"type": "force", "reason": "默认力导向布局"}
    return graph


def build_echarts(graph: CharacterGraphData) -> dict[str, Any]:
    data = [
        {
            "id": n.id,
            "name": n.name,
            "symbolSize": n.size,
            "itemStyle": {"color": n.color},
            "label": {"show": True},
        }
        for n in graph.nodes
    ]
    links = [
        {
            "source": e.source,
            "target": e.target,
            "value": e.strength,
            "lineStyle": {"width": max(1, e.strength // 2), "color": e.color},
            "label": {"show": True, "formatter": e.relation},
        }
        for e in graph.edges
    ]
    return {
        "series": [
            {
                "type": "graph",
                "layout": "force",
                "roam": True,
                "label": {"show": True},
                "data": data,
                "links": links,
            }
        ]
    }


def build_react_flow(graph: CharacterGraphData) -> dict[str, Any]:
    return {
        "nodes": [
            {
                "id": n.id,
                "data": {"label": n.name, "roleLevel": n.roleLevel},
                "style": {"width": n.size, "height": n.size, "background": n.color},
            }
            for n in graph.nodes
        ],
        "edges": [
            {
                "id": e.id,
                "source": e.source,
                "target": e.target,
                "label": e.relation,
                "data": {"strength": e.strength, "relationType": e.relationType},
                "style": {"stroke": e.color, "strokeWidth": max(1, e.strength // 2)},
            }
            for e in graph.edges
        ],
    }


def build_cytoscape(graph: CharacterGraphData) -> dict[str, Any]:
    return {
        "elements": {
            "nodes": [{"data": {"id": n.id, "label": n.name}} for n in graph.nodes],
            "edges": [
                {
                    "data": {
                        "id": e.id,
                        "source": e.source,
                        "target": e.target,
                        "label": e.relation,
                    }
                }
                for e in graph.edges
            ],
        }
    }


def build_mermaid(graph: CharacterGraphData) -> str:
    node_map = {n.id: n for n in graph.nodes}
    lines = ["graph TD"]
    for edge in graph.edges[:80]:
        src = node_map.get(edge.source)
        tgt = node_map.get(edge.target)
        s_label = src.name if src else edge.source
        t_label = tgt.name if tgt else edge.target
        rel = edge.relation.replace('"', "'")
        lines.append(f'  {s_label} ---|{rel}| {t_label}')
    return "\n".join(lines) if len(lines) > 1 else "graph TD\n  empty[暂无关系]"


async def get_latest_snapshot(
    db: AsyncSession, book_id: uuid.UUID
) -> CharacterGraphSnapshot | None:
    result = await db.execute(
        select(CharacterGraphSnapshot)
        .where(CharacterGraphSnapshot.book_id == book_id)
        .order_by(CharacterGraphSnapshot.created_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def list_corrections(db: AsyncSession, book_id: uuid.UUID) -> list[CharacterGraphCorrection]:
    result = await db.execute(
        select(CharacterGraphCorrection)
        .where(CharacterGraphCorrection.book_id == book_id)
        .order_by(CharacterGraphCorrection.created_at.asc())
    )
    return list(result.scalars().all())


def corrections_to_prompt_text(corrections: list[CharacterGraphCorrection]) -> str:
    if not corrections:
        return "（无）"
    lines = []
    for c in corrections:
        lines.append(
            f"- {c.source_name} 与 {c.target_name}：关系={c.relation}，强度={c.strength}，"
            f"双向={c.bidirectional}，类型={c.relation_type}；原因：{c.reason or '用户修正'}"
        )
    return "\n".join(lines)


def apply_corrections_to_graph(
    graph: CharacterGraphData,
    corrections: list[CharacterGraphCorrection],
    *,
    chapter_order: int,
) -> CharacterGraphData:
    """用户修正覆盖边与历史。"""
    name_to_node_id: dict[str, str] = {}
    for n in graph.nodes:
        name_to_node_id[n.name] = n.id
        if n.character_id:
            name_to_node_id[str(n.character_id)] = n.id

    def resolve_id(name: str) -> str:
        return name_to_node_id.get(name, name)

    edge_map = {(e.source, e.target): e for e in graph.edges}
    edge_map.update({(e.target, e.source): e for e in graph.edges if e.bidirectional})

    for corr in corrections:
        src = resolve_id(corr.source_name.strip())
        tgt = resolve_id(corr.target_name.strip())
        rtype = corr.relation_type if corr.relation_type != "unknown" else infer_relation_type(corr.relation)
        edge = CharacterGraphEdge(
            id=_edge_id(src, tgt, corr.relation),
            source=src,
            target=tgt,
            relation=corr.relation,
            relationType=rtype,
            strength=corr.strength,
            bidirectional=corr.bidirectional,
            color=relation_color(rtype),
            evidence=corr.reason or "用户修正",
            locked=True,
        )
        edge_map[(src, tgt)] = edge
        if corr.bidirectional:
            edge_map[(tgt, src)] = edge

        hist_key = (src, tgt)
        found = False
        for h in graph.relationHistories:
            if (h.source, h.target) == hist_key or (h.source, h.target) == (tgt, src):
                h.currentRelation = corr.relation
                h.history.append(
                    RelationHistoryEntry(
                        chapter=corr.chapter_order or chapter_order,
                        relation=corr.relation,
                        strength=corr.strength,
                        reason=corr.reason or "用户修正",
                    )
                )
                found = True
                break
        if not found:
            graph.relationHistories.append(
                RelationHistory(
                    source=src,
                    target=tgt,
                    currentRelation=corr.relation,
                    history=[
                        RelationHistoryEntry(
                            chapter=corr.chapter_order or chapter_order,
                            relation=corr.relation,
                            strength=corr.strength,
                            reason=corr.reason or "用户修正",
                        )
                    ],
                )
            )
        graph.timelineChanges.append(
            {
                "chapter": corr.chapter_order or chapter_order,
                "source": corr.source_name,
                "target": corr.target_name,
                "relation": corr.relation,
                "reason": "user_correction",
            }
        )

    graph.edges = list({e.id: e for e in edge_map.values()}.values())
    return enrich_visual_exports(graph)


def parse_llm_graph_payload(raw: dict[str, Any], characters: list[Character]) -> CharacterGraphData:
    """将 LLM JSON 归一化为 CharacterGraphData。"""
    name_to_char = {c.name: c for c in characters}
    id_to_char = {str(c.id): c for c in characters}

    nodes: list[CharacterGraphNode] = []
    for item in raw.get("nodes") or []:
        if not isinstance(item, dict):
            continue
        name = (item.get("name") or item.get("id") or "").strip()
        if not name:
            continue
        node_id = (item.get("id") or name).strip()
        char = name_to_char.get(name) or id_to_char.get(node_id)
        if char:
            node_id = str(char.id)
        nodes.append(
            CharacterGraphNode(
                id=node_id,
                name=name,
                character_id=char.id if char else None,
                aliases=item.get("aliases") or [],
                identity=str(item.get("identity") or ""),
                camp=str(item.get("camp") or ""),
                roleLevel=str(item.get("roleLevel") or item.get("role_level") or "普通角色"),
                status=str(item.get("status") or "存活"),
                firstAppear=int(item.get("firstAppear") or item.get("first_appear") or 0),
                lastAppear=int(item.get("lastAppear") or item.get("last_appear") or 0),
                emotion=str(item.get("emotion") or ""),
                color=str(item.get("color") or "#5B8FF9"),
                size=int(item.get("size") or role_level_size(str(item.get("roleLevel") or "普通角色"))),
            )
        )

    known_ids = {n.id for n in nodes} | {n.name for n in nodes}
    edges: list[CharacterGraphEdge] = []
    for item in raw.get("edges") or []:
        if not isinstance(item, dict):
            continue
        source = str(item.get("source") or "").strip()
        target = str(item.get("target") or "").strip()
        relation = str(item.get("relation") or "相关").strip()
        if not source or not target:
            continue
        if source in name_to_char:
            source = str(name_to_char[source].id)
        if target in name_to_char:
            target = str(name_to_char[target].id)
        rtype = str(item.get("relationType") or item.get("relation_type") or infer_relation_type(relation))
        edges.append(
            CharacterGraphEdge(
                id=str(item.get("id") or _edge_id(source, target, relation)),
                source=source,
                target=target,
                relation=relation,
                relationType=rtype,
                strength=int(item.get("strength") or 5),
                bidirectional=bool(item.get("bidirectional", True)),
                color=str(item.get("color") or relation_color(rtype)),
                evidence=str(item.get("evidence") or ""),
            )
        )
        known_ids.add(source)
        known_ids.add(target)

    histories: list[RelationHistory] = []
    for item in raw.get("relationHistories") or raw.get("relation_histories") or []:
        if not isinstance(item, dict):
            continue
        entries = []
        for h in item.get("history") or []:
            if isinstance(h, dict):
                entries.append(
                    RelationHistoryEntry(
                        chapter=int(h.get("chapter") or 0),
                        relation=str(h.get("relation") or ""),
                        strength=int(h.get("strength") or 5),
                        reason=str(h.get("reason") or ""),
                    )
                )
        histories.append(
            RelationHistory(
                source=str(item.get("source") or ""),
                target=str(item.get("target") or ""),
                currentRelation=str(item.get("currentRelation") or item.get("current_relation") or ""),
                history=entries,
            )
        )

    graph = CharacterGraphData(
        chapter=int(raw.get("chapter") or 0),
        novelType=str(raw.get("novelType") or raw.get("novel_type") or ""),
        layoutSuggestion=raw.get("layoutSuggestion") or raw.get("layout_suggestion") or {},
        nodes=nodes,
        edges=edges,
        relationHistories=histories,
        updatedRelations=list(raw.get("updatedRelations") or raw.get("updated_relations") or []),
        removedOrInactiveCharacters=list(
            raw.get("removedOrInactiveCharacters") or raw.get("removed_or_inactive_characters") or []
        ),
        mainLoveLine=normalize_string_list(raw.get("mainLoveLine") or raw.get("main_love_line")),
        villainNetwork=normalize_string_list(raw.get("villainNetwork") or raw.get("villain_network")),
        newCharacters=normalize_string_list(raw.get("newCharacters") or raw.get("new_characters")),
        campClusters=list(raw.get("campClusters") or raw.get("camp_clusters") or []),
        conflicts=list(raw.get("conflicts") or []),
        pendingInferences=list(raw.get("pendingInferences") or raw.get("pending_inferences") or []),
        timelineChanges=list(raw.get("timelineChanges") or raw.get("timeline_changes") or []),
        characterDriftWarnings=list(
            raw.get("characterDriftWarnings") or raw.get("character_drift_warnings") or []
        ),
        mermaid=str(raw.get("mermaid") or ""),
    )
    return enrich_visual_exports(graph)


def _extract_json_object(text: str) -> dict[str, Any]:
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            return json.loads(text[start : end + 1])
        raise


async def save_snapshot(
    db: AsyncSession,
    book_id: uuid.UUID,
    graph: CharacterGraphData,
    *,
    chapter_id: uuid.UUID | None,
    chapter_order: int,
    source: str,
) -> CharacterGraphSnapshot:
    snap = CharacterGraphSnapshot(
        book_id=book_id,
        chapter_id=chapter_id,
        chapter_order=chapter_order,
        graph_data=graph_to_storable_dict(graph),
        source=source,
    )
    db.add(snap)
    await db.flush()
    return snap


class CharacterGraphService:
    def __init__(self, db: AsyncSession, router: ModelRouter | None = None):
        self.db = db
        self.router = router or get_model_router()

    async def load_characters(self, book_id: uuid.UUID) -> list[Character]:
        result = await self.db.execute(select(Character).where(Character.book_id == book_id))
        return list(result.scalars().all())

    async def get_or_seed_graph(
        self, book: Book, characters: list[Character], chapter_order: int = 0
    ) -> CharacterGraphData:
        latest = await get_latest_snapshot(self.db, book.id)
        if latest and latest.graph_data:
            try:
                return coerce_character_graph_data(latest.graph_data)
            except ValidationError:
                pass
        return build_seed_graph(book, characters, chapter_order=chapter_order)

    async def update_from_chapter(
        self,
        book: Book,
        chapter: Chapter,
        *,
        user: User | None = None,
    ) -> CharacterGraphSnapshot:
        content = html_to_plain(chapter.content or "")
        if not content.strip():
            raise ValueError("章节正文为空，无法更新关系图")

        characters = await self.load_characters(book.id)
        corrections = await list_corrections(self.db, book.id)
        previous = await self.get_or_seed_graph(book, characters, chapter.order_index)

        roster = format_character_roster(characters, book)
        roster_text = json.dumps(roster, ensure_ascii=False, indent=2)
        novel_cfg = get_novel_config(book)
        prompt = render_template(
            PromptTemplate.CHARACTER_GRAPH_UPDATE,
            novel_type=escape_fstring(novel_cfg.novel_type or book.genre or "其他"),
            chapter_order=chapter.order_index,
            chapter_title=escape_fstring(chapter.title or f"第{chapter.order_index}章"),
            character_roster=escape_fstring(roster_text[:8000]),
            user_corrections=escape_fstring(corrections_to_prompt_text(corrections)),
            previous_graph_json=escape_fstring(_compact_graph_for_prompt(previous)),
            chapter_text=escape_fstring(content[:12000]),
        )
        system = (
            "你是长篇小说人物关系图引擎。只输出合法 JSON，可被 JSON.parse 解析。"
            "用户修正优先级最高。"
        )
        resp = await self.router.complete(
            TaskType.CHARACTER_GRAPH,
            [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            temperature=0.25,
            response_format={"type": "json_object"},
        )
        raw = _extract_json_object(resp.content)
        graph = parse_llm_graph_payload(raw, characters)
        graph.chapter = chapter.order_index
        graph = apply_corrections_to_graph(graph, corrections, chapter_order=chapter.order_index)
        return await save_snapshot(
            self.db,
            book.id,
            graph,
            chapter_id=chapter.id,
            chapter_order=chapter.order_index,
            source="ai",
        )

    async def apply_user_correction(
        self,
        book: Book,
        body: CharacterGraphCorrectionCreate,
        user: User,
    ) -> CharacterGraphSnapshot:
        corr = CharacterGraphCorrection(
            book_id=book.id,
            user_id=user.id,
            source_name=body.source_name.strip(),
            target_name=body.target_name.strip(),
            relation=body.relation.strip(),
            strength=body.strength,
            bidirectional=body.bidirectional,
            relation_type=body.relation_type or infer_relation_type(body.relation),
            reason=body.reason or "用户修正",
            chapter_order=body.chapter_order,
        )
        self.db.add(corr)
        await self.db.flush()

        characters = await self.load_characters(book.id)
        chapter_order = body.chapter_order or 0
        latest = await get_latest_snapshot(self.db, book.id)
        if latest and latest.graph_data:
            try:
                graph = coerce_character_graph_data(latest.graph_data)
            except ValidationError:
                graph = build_seed_graph(book, characters, chapter_order=chapter_order)
        else:
            graph = build_seed_graph(book, characters, chapter_order=chapter_order)

        all_corrections = await list_corrections(self.db, book.id)
        graph = apply_corrections_to_graph(
            graph, all_corrections, chapter_order=chapter_order or graph.chapter
        )
        return await save_snapshot(
            self.db,
            book.id,
            graph,
            chapter_id=latest.chapter_id if latest else None,
            chapter_order=chapter_order or (latest.chapter_order if latest else 0),
            source="correction",
        )


async def clear_graph_snapshots_for_book(db: AsyncSession, book_id: uuid.UUID) -> int:
    r = await db.execute(
        delete(CharacterGraphSnapshot).where(CharacterGraphSnapshot.book_id == book_id)
    )
    return r.rowcount or 0
