from collections import deque

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Entity, Relation
from ..schemas import GraphQueryRequest


def execute_graph_query(db: Session, case_id: str, query: GraphQueryRequest) -> dict:
    entities = list(db.scalars(select(Entity).where(Entity.case_id == case_id)))
    relations = list(db.scalars(select(Relation).where(Relation.case_id == case_id)))
    entity_map = {item.id: item for item in entities}
    allowed_relations = [
        item
        for item in relations
        if not query.relation_types or item.relation_type in query.relation_types
    ]
    adjacency: dict[str, list[str]] = {item.id: [] for item in entities}
    for relation in allowed_relations:
        adjacency[relation.source_entity_id].append(relation.target_entity_id)
        adjacency[relation.target_entity_id].append(relation.source_entity_id)

    candidates = set(entity_map)
    if query.anchor_entity_id:
        candidates = {query.anchor_entity_id}
        queue = deque([(query.anchor_entity_id, 0)])
        while queue:
            current, depth = queue.popleft()
            if depth >= query.max_hops:
                continue
            for neighbor in adjacency.get(current, []):
                if neighbor not in candidates:
                    candidates.add(neighbor)
                    queue.append((neighbor, depth + 1))

    text = query.text.casefold().strip() if query.text else None
    filtered = [
        entity
        for entity in entities
        if entity.id in candidates
        and entity.confidence >= query.min_confidence
        and (not query.kinds or entity.kind in query.kinds)
        and (
            not text
            or text in entity.label.casefold()
            or text in entity.normalized_value.casefold()
        )
    ]
    filtered.sort(key=lambda item: (-item.confidence, item.kind.value, item.label))
    matched_count = len(filtered)
    filtered = filtered[: query.limit]
    selected_ids = {item.id for item in filtered}
    selected_relations = [
        item
        for item in allowed_relations
        if item.source_entity_id in selected_ids and item.target_entity_id in selected_ids
    ]
    return {
        "entities": filtered,
        "relations": selected_relations,
        "matched_entity_count": matched_count,
        "truncated": matched_count > query.limit,
    }
