from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

import httpx

from ..models import EntityKind


@dataclass(slots=True)
class DiscoveredEntity:
    kind: EntityKind
    value: str
    label: str | None = None
    confidence: float = 0.7
    attributes: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class DiscoveredRelation:
    source_kind: EntityKind
    source_value: str
    target_kind: EntityKind
    target_value: str
    relation_type: str
    confidence: float = 0.7


@dataclass(slots=True)
class CollectedEvidence:
    title: str
    summary: str
    raw_data: dict[str, Any]
    source_url: str | None = None
    confidence: float = 0.7
    entity_kind: EntityKind | None = None
    entity_value: str | None = None


@dataclass(slots=True)
class CollectorResult:
    entities: list[DiscoveredEntity] = field(default_factory=list)
    relations: list[DiscoveredRelation] = field(default_factory=list)
    evidence: list[CollectedEvidence] = field(default_factory=list)


class Collector(ABC):
    name: str
    description: str
    supported_kinds: frozenset[EntityKind]
    passive: bool = True
    requires_key: bool = False

    @abstractmethod
    async def collect(
        self, kind: EntityKind, normalized_value: str, client: httpx.AsyncClient
    ) -> CollectorResult:
        raise NotImplementedError
