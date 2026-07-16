import hashlib

import httpx

from ..models import EntityKind
from ..normalization import domain_from_seed
from .base import (
    CollectedEvidence,
    Collector,
    CollectorResult,
    DiscoveredEntity,
    DiscoveredRelation,
)


class DemoCollector(Collector):
    name = "demo"
    description = "Deterministic offline fixture data for demos and development"
    supported_kinds = frozenset(
        {EntityKind.DOMAIN, EntityKind.EMAIL, EntityKind.URL, EntityKind.USERNAME, EntityKind.IP}
    )

    async def collect(
        self, kind: EntityKind, normalized_value: str, client: httpx.AsyncClient
    ) -> CollectorResult:
        del client
        domain = domain_from_seed(kind, normalized_value)
        result = CollectorResult()
        if domain:
            octet = hashlib.sha256(domain.encode()).digest()[0] % 200 + 1
            ip = f"203.0.113.{octet}"
            nameserver = f"ns1.{domain}"
            organization = "Example Research Network"
            result.entities.extend(
                [
                    DiscoveredEntity(EntityKind.DOMAIN, domain, confidence=1.0),
                    DiscoveredEntity(
                        EntityKind.IP,
                        ip,
                        confidence=0.95,
                        attributes={"fixture": True, "network": "TEST-NET-3"},
                    ),
                    DiscoveredEntity(EntityKind.NAMESERVER, nameserver, confidence=0.9),
                    DiscoveredEntity(EntityKind.ORGANIZATION, organization, confidence=0.8),
                    DiscoveredEntity(
                        EntityKind.CERTIFICATE,
                        f"sha256:{hashlib.sha256(domain.encode()).hexdigest()[:24]}",
                        label=f"TLS certificate for {domain}",
                        confidence=0.85,
                    ),
                ]
            )
            result.relations.extend(
                [
                    DiscoveredRelation(
                        EntityKind.DOMAIN, domain, EntityKind.IP, ip, "resolves_to", 0.95
                    ),
                    DiscoveredRelation(
                        EntityKind.DOMAIN,
                        domain,
                        EntityKind.NAMESERVER,
                        nameserver,
                        "uses_nameserver",
                        0.9,
                    ),
                    DiscoveredRelation(
                        EntityKind.IP,
                        ip,
                        EntityKind.ORGANIZATION,
                        organization,
                        "announced_by",
                        0.8,
                    ),
                    DiscoveredRelation(
                        EntityKind.CERTIFICATE,
                        f"sha256:{hashlib.sha256(domain.encode()).hexdigest()[:24]}",
                        EntityKind.DOMAIN,
                        domain,
                        "issued_for",
                        0.85,
                    ),
                ]
            )
            raw = {
                "fixture": True,
                "domain": domain,
                "addresses": [ip],
                "nameservers": [nameserver],
                "notice": "Synthetic TEST-NET data; not a live lookup",
            }
            result.evidence.append(
                CollectedEvidence(
                    title=f"Offline profile for {domain}",
                    summary=(
                        "Synthetic DNS, network, and certificate observations generated "
                        "for evaluation."
                    ),
                    raw_data=raw,
                    confidence=0.95,
                    entity_kind=EntityKind.DOMAIN,
                    entity_value=domain,
                )
            )
        else:
            result.entities.append(DiscoveredEntity(kind, normalized_value, confidence=1.0))
            result.evidence.append(
                CollectedEvidence(
                    title=f"Offline seed record: {normalized_value}",
                    summary="Seed retained as a normalized entity; no network request was made.",
                    raw_data={"fixture": True, "kind": kind.value, "value": normalized_value},
                    confidence=1.0,
                    entity_kind=kind,
                    entity_value=normalized_value,
                )
            )
        return result
