from .base import Collector
from .certificates import CertificateTransparencyCollector
from .demo import DemoCollector
from .dns import DNSCollector
from .rdap import RDAPCollector

collector_registry: dict[str, Collector] = {
    collector.name: collector
    for collector in [
        DemoCollector(),
        DNSCollector(),
        RDAPCollector(),
        CertificateTransparencyCollector(),
    ]
}
