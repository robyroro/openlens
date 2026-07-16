from collections import Counter, deque

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Entity, Relation


def _betweenness(nodes: list[str], adjacency: dict[str, list[tuple[str, str]]]) -> dict[str, float]:
    scores = dict.fromkeys(nodes, 0.0)
    if len(nodes) < 3:
        return scores
    step = max(1, len(nodes) // 64)
    sources = nodes[::step][:64]
    for source in sources:
        stack: list[str] = []
        predecessors: dict[str, list[str]] = {node: [] for node in nodes}
        paths = dict.fromkeys(nodes, 0.0)
        paths[source] = 1.0
        distance = dict.fromkeys(nodes, -1)
        distance[source] = 0
        queue = deque([source])
        while queue:
            current = queue.popleft()
            stack.append(current)
            for neighbor, _ in adjacency[current]:
                if distance[neighbor] < 0:
                    queue.append(neighbor)
                    distance[neighbor] = distance[current] + 1
                if distance[neighbor] == distance[current] + 1:
                    paths[neighbor] += paths[current]
                    predecessors[neighbor].append(current)
        dependency = dict.fromkeys(nodes, 0.0)
        while stack:
            target = stack.pop()
            if paths[target]:
                coefficient = (1.0 + dependency[target]) / paths[target]
                for predecessor in predecessors[target]:
                    dependency[predecessor] += paths[predecessor] * coefficient
            if target != source:
                scores[target] += dependency[target]
    sample_scale = len(nodes) / len(sources)
    normalization = max((len(nodes) - 1) * (len(nodes) - 2), 1)
    return {
        node: min(1.0, (value * sample_scale) / normalization) for node, value in scores.items()
    }


def _pagerank(nodes: list[str], adjacency: dict[str, list[tuple[str, str]]]) -> dict[str, float]:
    if not nodes:
        return {}
    damping = 0.85
    ranks = dict.fromkeys(nodes, 1.0 / len(nodes))
    for _ in range(30):
        dangling = sum(ranks[node] for node in nodes if not adjacency[node]) / len(nodes)
        updated = {}
        for node in nodes:
            inbound = sum(
                ranks[neighbor] / len(adjacency[neighbor])
                for neighbor, _ in adjacency[node]
                if adjacency[neighbor]
            )
            updated[node] = (1 - damping) / len(nodes) + damping * (inbound + dangling)
        ranks = updated
    return ranks


def _components(
    nodes: list[str], adjacency: dict[str, list[tuple[str, str]]], entities: dict[str, Entity]
) -> list[dict]:
    unseen = set(nodes)
    output: list[dict] = []
    while unseen:
        start = min(unseen)
        queue = deque([start])
        unseen.remove(start)
        members: list[str] = []
        while queue:
            current = queue.popleft()
            members.append(current)
            for neighbor, _ in adjacency[current]:
                if neighbor in unseen:
                    unseen.remove(neighbor)
                    queue.append(neighbor)
        members.sort()
        output.append(
            {
                "size": len(members),
                "entity_ids": members,
                "kind_distribution": dict(
                    sorted(Counter(entities[item].kind.value for item in members).items())
                ),
            }
        )
    output.sort(key=lambda item: (-item["size"], item["entity_ids"][0]))
    return [{"id": index + 1, **item} for index, item in enumerate(output)]


def _articulation_points(
    nodes: list[str], adjacency: dict[str, list[tuple[str, str]]]
) -> list[str]:
    if len(nodes) > 1_000:
        return []
    visited: set[str] = set()
    discovery: dict[str, int] = {}
    low: dict[str, int] = {}
    parent: dict[str, str | None] = {}
    points: set[str] = set()
    clock = 0

    def visit(node: str) -> None:
        nonlocal clock
        visited.add(node)
        clock += 1
        discovery[node] = low[node] = clock
        children = 0
        for neighbor, _ in adjacency[node]:
            if neighbor not in visited:
                parent[neighbor] = node
                children += 1
                visit(neighbor)
                low[node] = min(low[node], low[neighbor])
                if parent.get(node) is None and children > 1:
                    points.add(node)
                if parent.get(node) is not None and low[neighbor] >= discovery[node]:
                    points.add(node)
            elif neighbor != parent.get(node):
                low[node] = min(low[node], discovery[neighbor])

    for node in nodes:
        if node not in visited:
            parent[node] = None
            visit(node)
    return sorted(points)


def analyze_graph(db: Session, case_id: str) -> dict:
    entity_list = list(db.scalars(select(Entity).where(Entity.case_id == case_id)))
    relations = list(db.scalars(select(Relation).where(Relation.case_id == case_id)))
    entities = {item.id: item for item in entity_list}
    nodes = sorted(entities)
    adjacency: dict[str, list[tuple[str, str]]] = {node: [] for node in nodes}
    for relation in relations:
        if relation.source_entity_id not in adjacency or relation.target_entity_id not in adjacency:
            continue
        adjacency[relation.source_entity_id].append((relation.target_entity_id, relation.id))
        if relation.source_entity_id != relation.target_entity_id:
            adjacency[relation.target_entity_id].append((relation.source_entity_id, relation.id))

    ranks = _pagerank(nodes, adjacency)
    betweenness = _betweenness(nodes, adjacency)
    central = sorted(
        nodes,
        key=lambda node: (ranks.get(node, 0), len(adjacency[node]), entities[node].label),
        reverse=True,
    )[:10]
    confidence = Counter(
        "high" if item.confidence >= 0.85 else "medium" if item.confidence >= 0.6 else "low"
        for item in entity_list
    )
    possible_edges = len(nodes) * (len(nodes) - 1) / 2
    components = _components(nodes, adjacency, entities) if nodes else []
    return {
        "entity_count": len(nodes),
        "relation_count": len(relations),
        "density": round(len(relations) / possible_edges, 6) if possible_edges else 0,
        "connected_component_count": len(components),
        "orphan_count": sum(not adjacency[node] for node in nodes),
        "kind_distribution": dict(sorted(Counter(item.kind.value for item in entity_list).items())),
        "relation_type_distribution": dict(
            sorted(Counter(item.relation_type for item in relations).items())
        ),
        "confidence_distribution": {
            key: confidence.get(key, 0) for key in ("high", "medium", "low")
        },
        "central_entities": [
            {
                "entity": entities[node],
                "degree": len(adjacency[node]),
                "degree_centrality": round(len(adjacency[node]) / max(len(nodes) - 1, 1), 6),
                "betweenness_centrality": round(betweenness.get(node, 0), 6),
                "pagerank": round(ranks.get(node, 0), 6),
            }
            for node in central
        ],
        "components": components[:50],
        "articulation_entity_ids": _articulation_points(nodes, adjacency),
    }


def shortest_path(db: Session, case_id: str, source_id: str, target_id: str) -> dict:
    relations = list(db.scalars(select(Relation).where(Relation.case_id == case_id)))
    adjacency: dict[str, list[tuple[str, str]]] = {}
    for relation in relations:
        adjacency.setdefault(relation.source_entity_id, []).append(
            (relation.target_entity_id, relation.id)
        )
        adjacency.setdefault(relation.target_entity_id, []).append(
            (relation.source_entity_id, relation.id)
        )
    if source_id == target_id:
        return {"found": True, "entity_ids": [source_id], "relation_ids": [], "hops": 0}
    queue = deque([source_id])
    previous: dict[str, tuple[str, str] | None] = {source_id: None}
    while queue:
        current = queue.popleft()
        for neighbor, relation_id in adjacency.get(current, []):
            if neighbor in previous:
                continue
            previous[neighbor] = (current, relation_id)
            if neighbor == target_id:
                entity_ids = [target_id]
                relation_ids = []
                cursor = target_id
                while previous[cursor] is not None:
                    parent, edge = previous[cursor]
                    relation_ids.append(edge)
                    entity_ids.append(parent)
                    cursor = parent
                entity_ids.reverse()
                relation_ids.reverse()
                return {
                    "found": True,
                    "entity_ids": entity_ids,
                    "relation_ids": relation_ids,
                    "hops": len(relation_ids),
                }
            queue.append(neighbor)
    return {"found": False, "entity_ids": [], "relation_ids": [], "hops": 0}
