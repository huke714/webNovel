"use client";

import { useMemo } from "react";
import type { CharacterGraphData, CharacterGraphEdge, CharacterGraphNode } from "@webnovel/shared";

type LayoutNode = CharacterGraphNode & { x: number; y: number };

function nodeLabel(node: CharacterGraphNode, idToName: Map<string, string>): string {
  return node.name || idToName.get(node.id) || node.id;
}

/** 轻量力导向近似：环形初始 + 边牵引 */
function computeLayout(
  nodes: CharacterGraphNode[],
  edges: CharacterGraphEdge[],
  width: number,
  height: number
): LayoutNode[] {
  if (!nodes.length) return [];
  const cx = width / 2;
  const cy = height / 2;
  const radius = Math.min(width, height) * 0.36;
  const idToIndex = new Map(nodes.map((n, i) => [n.id, i]));
  const positions = nodes.map((n, i) => {
    const angle = (2 * Math.PI * i) / nodes.length - Math.PI / 2;
    return {
      ...n,
      x: cx + radius * Math.cos(angle),
      y: cy + radius * Math.sin(angle),
    };
  });

  for (let iter = 0; iter < 48; iter++) {
    for (let i = 0; i < positions.length; i++) {
      for (let j = i + 1; j < positions.length; j++) {
        const dx = positions[j].x - positions[i].x;
        const dy = positions[j].y - positions[i].y;
        const dist = Math.sqrt(dx * dx + dy * dy) || 1;
        const repulse = 1200 / (dist * dist);
        const fx = (dx / dist) * repulse;
        const fy = (dy / dist) * repulse;
        positions[i].x -= fx;
        positions[i].y -= fy;
        positions[j].x += fx;
        positions[j].y += fy;
      }
    }
    for (const e of edges) {
      const si = idToIndex.get(e.source);
      const ti = idToIndex.get(e.target);
      if (si == null || ti == null) continue;
      const a = positions[si];
      const b = positions[ti];
      const dx = b.x - a.x;
      const dy = b.y - a.y;
      const dist = Math.sqrt(dx * dx + dy * dy) || 1;
      const pull = (dist - 90) * 0.08;
      const fx = (dx / dist) * pull;
      const fy = (dy / dist) * pull;
      a.x += fx;
      a.y += fy;
      b.x -= fx;
      b.y -= fy;
    }
    for (const p of positions) {
      p.x = Math.max(40, Math.min(width - 40, p.x));
      p.y = Math.max(40, Math.min(height - 40, p.y));
    }
  }
  return positions;
}

export function CharacterGraphSvg({
  graph,
  width = 720,
  height = 480,
}: {
  graph: CharacterGraphData;
  width?: number;
  height?: number;
}) {
  const idToName = useMemo(() => {
    const m = new Map<string, string>();
    for (const n of graph.nodes) m.set(n.id, n.name);
    return m;
  }, [graph.nodes]);

  const layoutNodes = useMemo(
    () => computeLayout(graph.nodes, graph.edges, width, height),
    [graph.nodes, graph.edges, width, height]
  );

  const posById = useMemo(() => new Map(layoutNodes.map((n) => [n.id, n])), [layoutNodes]);

  if (!graph.nodes.length) {
    return (
      <p style={{ color: "var(--muted)", padding: "2rem", textAlign: "center" }}>
        暂无人物节点，请先同步人物表或更新本章图谱。
      </p>
    );
  }

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      width="100%"
      height={height}
      style={{ background: "var(--bg)", borderRadius: 8, border: "1px solid var(--border)" }}
      role="img"
      aria-label="人物关系图"
    >
      {graph.edges.map((e) => {
        const a = posById.get(e.source);
        const b = posById.get(e.target);
        if (!a || !b) return null;
        const mx = (a.x + b.x) / 2;
        const my = (a.y + b.y) / 2;
        const strokeW = Math.max(1, (e.strength ?? 5) / 2);
        return (
          <g key={e.id || `${e.source}-${e.target}-${e.relation}`}>
            <line
              x1={a.x}
              y1={a.y}
              x2={b.x}
              y2={b.y}
              stroke={e.color || "#8c8c8c"}
              strokeWidth={strokeW}
              strokeOpacity={0.85}
            />
            <text
              x={mx}
              y={my}
              fill="var(--muted)"
              fontSize={10}
              textAnchor="middle"
              dy={-4}
            >
              {e.relation}
            </text>
          </g>
        );
      })}
      {layoutNodes.map((n) => {
        const r = (n.size ?? 40) / 5;
        return (
          <g key={n.id}>
            <circle cx={n.x} cy={n.y} r={r} fill={n.color || "#5B8FF9"} stroke="var(--border)" strokeWidth={1} />
            <text
              x={n.x}
              y={n.y + r + 14}
              fill="var(--text)"
              fontSize={11}
              textAnchor="middle"
            >
              {nodeLabel(n, idToName)}
            </text>
            {n.roleLevel && n.roleLevel !== "普通角色" && (
              <text x={n.x} y={n.y - r - 6} fill="var(--accent)" fontSize={9} textAnchor="middle">
                {n.roleLevel}
              </text>
            )}
          </g>
        );
      })}
    </svg>
  );
}
