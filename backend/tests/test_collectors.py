import asyncio

import httpx

from app.collectors.certificates import CertificateTransparencyCollector
from app.collectors.demo import DemoCollector
from app.collectors.dns import DNSCollector
from app.collectors.rdap import RDAPCollector
from app.models import EntityKind


def run_collector(collector, kind, value, handler):
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await collector.collect(kind, value, client)

    return asyncio.run(run())


def test_demo_collector_is_deterministic_and_offline() -> None:
    async def run():
        async with httpx.AsyncClient() as client:
            first = await DemoCollector().collect(EntityKind.DOMAIN, "example.com", client)
            second = await DemoCollector().collect(EntityKind.DOMAIN, "example.com", client)
            return first, second

    first, second = asyncio.run(run())
    assert first.entities[1].value == second.entities[1].value
    assert first.evidence[0].raw_data["fixture"] is True
    assert {relation.relation_type for relation in first.relations} >= {
        "resolves_to",
        "uses_nameserver",
        "issued_for",
    }


def test_dns_collector_parses_typed_answers() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        record_type = request.url.params["type"]
        answers = {
            "A": [{"data": "93.184.216.34", "TTL": 300}],
            "AAAA": [],
            "NS": [{"data": "ns1.example.net.", "TTL": 600}],
            "MX": [{"data": "10 mail.example.com.", "TTL": 600}],
        }
        return httpx.Response(200, json={"Answer": answers[record_type]})

    result = run_collector(DNSCollector(), EntityKind.DOMAIN, "example.com", handler)
    assert {item.kind for item in result.entities} >= {
        EntityKind.IP,
        EntityKind.NAMESERVER,
        EntityKind.DOMAIN,
    }
    assert len(result.relations) == 3


def test_rdap_collector_retains_relevant_registration_fields() -> None:
    payload = {
        "handle": "EXAMPLE-1",
        "ldhName": "example.com",
        "status": ["active"],
        "events": [{"eventAction": "registration", "eventDate": "1995-01-01T00:00:00Z"}],
        "nameservers": [{"ldhName": "A.IANA-SERVERS.NET"}],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload, request=request)

    result = run_collector(RDAPCollector(), EntityKind.DOMAIN, "example.com", handler)
    assert result.evidence[0].raw_data["handle"] == "EXAMPLE-1"
    assert any(item.kind == EntityKind.NAMESERVER for item in result.entities)


def test_certificate_collector_deduplicates_subdomains() -> None:
    payload = [
        {"id": 1, "name_value": "www.example.com\n*.api.example.com"},
        {"id": 2, "name_value": "www.example.com\nother.invalid"},
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload, request=request)

    result = run_collector(
        CertificateTransparencyCollector(), EntityKind.DOMAIN, "example.com", handler
    )
    assert {item.value for item in result.entities} == {
        "example.com",
        "www.example.com",
        "api.example.com",
    }
    assert result.evidence[0].raw_data["record_count"] == 2
