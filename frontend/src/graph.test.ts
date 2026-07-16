import { describe, expect, it } from "vitest";

import { graphElements } from "./graph";

describe("graphElements", () => {
  it("maps entities and evidence-backed relations to React Flow elements", () => {
    const output = graphElements({
      entities: [
        {
          id: "domain",
          kind: "domain",
          value: "example.com",
          normalized_value: "example.com",
          label: "example.com",
          confidence: 1,
          attributes: {},
          first_seen_at: "2026-01-01T00:00:00Z",
          last_seen_at: "2026-01-01T00:00:00Z",
        },
        {
          id: "ip",
          kind: "ip",
          value: "203.0.113.10",
          normalized_value: "203.0.113.10",
          label: "203.0.113.10",
          confidence: 0.9,
          attributes: {},
          first_seen_at: "2026-01-01T00:00:00Z",
          last_seen_at: "2026-01-01T00:00:00Z",
        },
      ],
      relations: [
        {
          id: "edge",
          source_entity_id: "domain",
          target_entity_id: "ip",
          relation_type: "resolves_to",
          confidence: 0.95,
          evidence_ids: ["evidence"],
          first_seen_at: "2026-01-01T00:00:00Z",
        },
      ],
    });
    expect(output.nodes).toHaveLength(2);
    expect(output.edges[0]).toMatchObject({ source: "domain", target: "ip", animated: true });
  });
});
