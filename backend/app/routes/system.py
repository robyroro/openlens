from fastapi import APIRouter

from ..collectors import collector_registry
from ..schemas import CollectorInfo

router = APIRouter(tags=["system"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "openlens-api"}


@router.get("/collectors", response_model=list[CollectorInfo])
def list_collectors() -> list[CollectorInfo]:
    return [
        CollectorInfo(
            name=collector.name,
            description=collector.description,
            supported_kinds=sorted(collector.supported_kinds, key=lambda kind: kind.value),
            passive=collector.passive,
            requires_key=collector.requires_key,
        )
        for collector in collector_registry.values()
    ]
