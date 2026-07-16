from urllib.parse import urlencode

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


class DNSCollector(Collector):
    name = "dns"
    description = "Passive DNS snapshot via Cloudflare DNS-over-HTTPS"
    supported_kinds = frozenset({EntityKind.DOMAIN, EntityKind.EMAIL, EntityKind.URL})
    endpoint = "https://cloudflare-dns.com/dns-query"

    async def collect(
        self, kind: EntityKind, normalized_value: str, client: httpx.AsyncClient
    ) -> CollectorResult:
        domain = domain_from_seed(kind, normalized_value)
        if not domain:
            return CollectorResult()

        result = CollectorResult(
            entities=[DiscoveredEntity(EntityKind.DOMAIN, domain, confidence=1.0)]
        )
        all_raw: dict[str, object] = {}
        for record_type in ("A", "AAAA", "NS", "MX"):
            response = await client.get(
                self.endpoint,
                params={"name": domain, "type": record_type},
                headers={"accept": "application/dns-json"},
            )
            response.raise_for_status()
            payload = response.json()
            answers = payload.get("Answer", [])
            all_raw[record_type] = answers
            for answer in answers:
                data = str(answer.get("data", "")).rstrip(".")
                if not data:
                    continue
                if record_type in {"A", "AAAA"}:
                    target_kind = EntityKind.IP
                    relation_type = "resolves_to"
                elif record_type == "NS":
                    target_kind = EntityKind.NAMESERVER
                    relation_type = "uses_nameserver"
                else:
                    target_kind = EntityKind.DOMAIN
                    data = data.split()[-1].rstrip(".")
                    relation_type = "receives_mail_at"
                result.entities.append(
                    DiscoveredEntity(
                        target_kind,
                        data,
                        confidence=0.95,
                        attributes={"dns_type": record_type, "ttl": answer.get("TTL")},
                    )
                )
                result.relations.append(
                    DiscoveredRelation(
                        EntityKind.DOMAIN, domain, target_kind, data, relation_type, 0.95
                    )
                )

        source_url = f"{self.endpoint}?{urlencode({'name': domain, 'type': 'A'})}"
        result.evidence.append(
            CollectedEvidence(
                title=f"DNS snapshot for {domain}",
                summary=f"Resolved {sum(len(v) for v in all_raw.values())} current DNS answers.",
                raw_data=all_raw,
                source_url=source_url,
                confidence=0.95,
                entity_kind=EntityKind.DOMAIN,
                entity_value=domain,
            )
        )
        return result
