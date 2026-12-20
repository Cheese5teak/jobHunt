import hashlib
import json
import re
from urllib.parse import urlsplit

from pydantic import HttpUrl

URL_VERSION = 1
TRACKING = {"utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term"}


def canonicalize(url: str) -> str:
    if re.search(r"[\s\\\x00-\x1f\x7f]|%(?![a-fA-F0-9]{2})", url):
        raise ValueError("Invalid URL")
    parts = urlsplit(url)
    if (parts.scheme not in {"http", "https"} or not parts.hostname
            or "@" in parts.netloc or parts.netloc.endswith(":") or "%" in parts.netloc):
        raise ValueError("Invalid HTTP URL")
    HttpUrl(url)
    host = parts.hostname.lower()
    if ":" in host:
        host = f"[{host}]"
    if parts.port is not None and parts.port != {"https": 443, "http": 80}[parts.scheme]:
        host += f":{parts.port}"
    query = "&".join(p for p in parts.query.split("&")
                     if p.partition("=")[0].lower() not in TRACKING)
    return parts._replace(netloc=host, query=query).geturl()


def digest(value: object) -> str:
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()
