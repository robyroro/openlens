import pytest

from app.models import EntityKind
from app.normalization import is_public_ip, normalize_value


def test_normalizes_supported_seed_types() -> None:
    assert normalize_value(EntityKind.DOMAIN, "ExAmple.COM.") == "example.com"
    assert normalize_value(EntityKind.EMAIL, "Analyst@Example.COM") == "analyst@example.com"
    assert normalize_value(EntityKind.IP, "2001:0db8::1") == "2001:db8::1"
    assert (
        normalize_value(EntityKind.URL, "HTTPS://Example.com/a?q=1#fragment")
        == "https://example.com/a?q=1"
    )


@pytest.mark.parametrize("value", ["localhost", "http://example.com", "bad_domain.com", "-bad.com"])
def test_rejects_invalid_domains(value: str) -> None:
    with pytest.raises(ValueError):
        normalize_value(EntityKind.DOMAIN, value)


def test_public_ip_guard() -> None:
    assert is_public_ip("1.1.1.1")
    assert not is_public_ip("127.0.0.1")
    assert not is_public_ip("10.0.0.1")
