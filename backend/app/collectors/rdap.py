from urllib.parse import quote

import httpx

from ..models import EntityKind
from ..normalization import domain_from_seed, is_public_ip
from .base import (
    CollectedEvidence,
    Collector,
    CollectorResult,
    DiscoveredEntity,
    DiscoveredRelation,
)


class RDAPCollector(Collector):
    name = "rdap"
    description = "Registration and network ownership records via the RDAP bootstrap service"
    supported_kinds = frozenset(
        {EntityKind.DOMAIN, EntityKind.EMAIL, EntityKind.URL, EntityKind.IP}
    )

    async def collect(
        self, kind: EntityKind, normalized_value: str, client: httpx.AsyncClient
    ) -> CollectorResult:
        domain = domain_from_seed(kind, normalized_value)
        if domain:
            query_kind, query = "domain", domain
            root_kind = EntityKind.DOMAIN
        elif kind == EntityKind.IP:
            if not is_public_ip(normalized_value):
                raise ValueError("RDAP lookups are limited to globally routable IP addresses")
            query_kind, query = "ip", normalized_value
            root_kind = EntityKind.IP
        else:
            return CollectorResult()

        source_url = f"https://rdap.org/{query_kind}/{quote(query, safe=':.')}"
        response = await client.get(source_url)
        response.raise_for_status()
        payload = response.json()
        result = CollectorResult(entities=[DiscoveredEntity(root_kind, query, confidence=1.0)])

        handle = payload.get("handle")
        name = payload.get("name") or payload.get("ldhName")
        if handle or name:
            org_value = str(name or handle)
            result.entities.append(
                DiscoveredEntity(
                    EntityKind.ORGANIZATION,
                    org_value,
                    confidence=0.65,
                    attributes={"rdap_handle": handle, "roles": ["registrant_or_network"]},
                )
            )
            result.relations.append(
                DiscoveredRelation(
                    root_kind, query, EntityKind.ORGANIZATION, org_value, "registered_to", 0.65
                )
            )

        for nameserver in payload.get("nameservers", []):
            hostname = nameserver.get("ldhName") or nameserver.get("unicodeName")
            if hostname and domain:
                result.entities.append(
                    DiscoveredEntity(EntityKind.NAMESERVER, hostname, confidence=0.9)
                )
                result.relations.append(
                    DiscoveredRelation(
                        EntityKind.DOMAIN,
                        domain,
                        EntityKind.NAMESERVER,
                        hostname,
                        "uses_nameserver",
                        0.9,
                    )
                )

        events = {
            item.get("eventAction"): item.get("eventDate")
            for item in payload.get("events", [])
            if item.get("eventAction") and item.get("eventDate")
        }
        result.evidence.append(
            CollectedEvidence(
                title=f"RDAP record for {query}",
                summary=(
                    f"Registration record {handle or 'without a public handle'}; "
                    f"{len(events)} dated events."
                ),
                raw_data={
                    "handle": handle,
                    "name": name,
                    "status": payload.get("status", []),
                    "events": events,
                },
                source_url=str(response.url),
                confidence=0.85,
                entity_kind=root_kind,
                entity_value=query,
            )
        )
        return result
