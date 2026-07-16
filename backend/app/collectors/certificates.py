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


class CertificateTransparencyCollector(Collector):
    name = "certificates"
    description = "Public certificate-transparency observations from crt.sh"
    supported_kinds = frozenset({EntityKind.DOMAIN, EntityKind.EMAIL, EntityKind.URL})

    async def collect(
        self, kind: EntityKind, normalized_value: str, client: httpx.AsyncClient
    ) -> CollectorResult:
        domain = domain_from_seed(kind, normalized_value)
        if not domain:
            return CollectorResult()
        response = await client.get(
            "https://crt.sh/", params={"q": f"%.{domain}", "output": "json"}
        )
        response.raise_for_status()
        records = response.json()
        result = CollectorResult(
            entities=[DiscoveredEntity(EntityKind.DOMAIN, domain, confidence=1.0)]
        )
        seen_names: set[str] = set()
        for record in records[:500]:
            for raw_name in str(record.get("name_value", "")).splitlines():
                name = raw_name.removeprefix("*.").lower().rstrip(".")
                if name == domain or not name.endswith(f".{domain}") or name in seen_names:
                    continue
                seen_names.add(name)
                result.entities.append(
                    DiscoveredEntity(
                        EntityKind.DOMAIN,
                        name,
                        confidence=0.8,
                        attributes={"discovered_via": "certificate_transparency"},
                    )
                )
                result.relations.append(
                    DiscoveredRelation(
                        EntityKind.DOMAIN, name, EntityKind.DOMAIN, domain, "subdomain_of", 0.8
                    )
                )

        record_digest = hashlib.sha256(
            "|".join(str(item.get("id", "")) for item in records).encode()
        ).hexdigest()
        result.evidence.append(
            CollectedEvidence(
                title=f"Certificate transparency for {domain}",
                summary=(
                    f"Observed {len(records)} certificate entries and "
                    f"{len(seen_names)} unique subdomains."
                ),
                raw_data={
                    "record_count": len(records),
                    "unique_names": sorted(seen_names)[:500],
                    "record_id_digest": record_digest,
                    "truncated": len(records) > 500,
                },
                source_url=str(response.url),
                confidence=0.8,
                entity_kind=EntityKind.DOMAIN,
                entity_value=domain,
            )
        )
        return result
