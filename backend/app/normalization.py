import ipaddress
import re
from urllib.parse import urlsplit, urlunsplit

from .models import EntityKind

_USERNAME = re.compile(r"^[A-Za-z0-9_.-]{2,64}$")


def normalize_value(kind: EntityKind, raw_value: str) -> str:
    value = raw_value.strip()
    if not value:
        raise ValueError("Value cannot be empty")

    if kind in {EntityKind.DOMAIN, EntityKind.NAMESERVER}:
        value = value.lower().rstrip(".")
        if "://" in value or "/" in value or "@" in value:
            raise ValueError("Expected a hostname, not a URL or email address")
        try:
            value = value.encode("idna").decode("ascii")
        except UnicodeError as exc:
            raise ValueError("Invalid internationalized domain name") from exc
        if len(value) > 253 or "." not in value:
            raise ValueError("A fully-qualified domain name is required")
        labels = value.split(".")
        if any(
            not label
            or len(label) > 63
            or label.startswith("-")
            or label.endswith("-")
            or not re.fullmatch(r"[a-z0-9-]+", label)
            for label in labels
        ):
            raise ValueError("Invalid domain name")
        return value

    if kind == EntityKind.IP:
        try:
            return ipaddress.ip_address(value).compressed
        except ValueError as exc:
            raise ValueError("Invalid IPv4 or IPv6 address") from exc

    if kind == EntityKind.EMAIL:
        if value.count("@") != 1:
            raise ValueError("Invalid email address")
        local, domain = value.rsplit("@", 1)
        if not local or len(local) > 64:
            raise ValueError("Invalid email address")
        return f"{local.lower()}@{normalize_value(EntityKind.DOMAIN, domain)}"

    if kind == EntityKind.URL:
        parsed = urlsplit(value)
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
            raise ValueError("Only absolute HTTP(S) URLs are supported")
        host = parsed.hostname.encode("idna").decode("ascii").lower()
        port = f":{parsed.port}" if parsed.port else ""
        path = parsed.path or "/"
        return urlunsplit((parsed.scheme.lower(), f"{host}{port}", path, parsed.query, ""))

    if kind == EntityKind.USERNAME:
        if not _USERNAME.fullmatch(value):
            raise ValueError("Username must be 2-64 letters, digits, dots, dashes, or underscores")
        return value.lower()

    return " ".join(value.split()).casefold()


def is_public_ip(value: str) -> bool:
    address = ipaddress.ip_address(value)
    return address.is_global


def domain_from_seed(kind: EntityKind, normalized_value: str) -> str | None:
    if kind == EntityKind.DOMAIN:
        return normalized_value
    if kind == EntityKind.EMAIL:
        return normalized_value.rsplit("@", 1)[1]
    if kind == EntityKind.URL:
        return urlsplit(normalized_value).hostname
    return None
