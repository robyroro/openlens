import type { Edge, Node } from "@xyflow/react";
import type { Entity, GraphData } from "./types";

export const entityColors: Record<string, string> = {
  domain: "#75e6c1",
  ip: "#69b7ff",
  organization: "#f3bd67",
  nameserver: "#a993ff",
  certificate: "#ff8f83",
  email: "#e58cff",
  url: "#67d9ef",
  username: "#f28fb7",
  person: "#ffaf6d",
  location: "#9ac780",
  technology: "#8aa4ff",
  other: "#aab8b4",
};

function position(index: number, count: number) {
  if (index === 0) return { x: 0, y: 0 };
  const ring = Math.floor((index - 1) / 10) + 1;
  const ringStart = (ring - 1) * 10 + 1;
  const ringCount = Math.min(10 * ring, count - ringStart);
  const angle = ((index - ringStart) / Math.max(ringCount, 1)) * Math.PI * 2 - Math.PI / 2;
  const radius = 240 * ring;
  return { x: Math.cos(angle) * radius, y: Math.sin(angle) * radius };
}

export function graphElements(data: GraphData): { nodes: Node[]; edges: Edge[] } {
  const degree = new Map<string, number>();
  data.relations.forEach((relation) => {
    degree.set(relation.source_entity_id, (degree.get(relation.source_entity_id) ?? 0) + 1);
    degree.set(relation.target_entity_id, (degree.get(relation.target_entity_id) ?? 0) + 1);
  });
  const sorted = [...data.entities].sort(
    (a, b) => (degree.get(b.id) ?? 0) - (degree.get(a.id) ?? 0),
  );
  const nodes: Node[] = sorted.map((entity: Entity, index) => ({
    id: entity.id,
    position: position(index, sorted.length),
    data: { label: entity.label, entity },
    style: {
      color: "#edf8f4",
      background: "#10201c",
      border: `1px solid ${entityColors[entity.kind] ?? entityColors.other}`,
      borderRadius: 12,
      width: 178,
      padding: 12,
      boxShadow: `0 8px 32px color-mix(in srgb, ${entityColors[entity.kind] ?? entityColors.other} 14%, transparent)`,
      fontFamily: "IBM Plex Mono, monospace",
      fontSize: 11,
    },
  }));
  const edges: Edge[] = data.relations.map((relation) => ({
    id: relation.id,
    source: relation.source_entity_id,
    target: relation.target_entity_id,
    label: relation.relation_type.replaceAll("_", " "),
    animated: relation.confidence >= 0.9,
    style: { stroke: "#48655c", strokeWidth: 1.3 },
    labelStyle: { fill: "#8da39c", fontSize: 9 },
    labelBgStyle: { fill: "#091410", fillOpacity: 0.9 },
  }));
  return { nodes, edges };
}
