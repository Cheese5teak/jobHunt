"""Only request manually configured employer endpoints and single-job JSON-LD pages."""

from html.parser import HTMLParser
import ipaddress
import json
import socket
from threading import Lock
from urllib.parse import urlsplit

import httpx2 as http

from app.settings import ROOT
from .alerts import platform, safe_url
from .base import SourceConfig, SourceFailure
from .http_client import Fetcher
from .leads import promote, report, row
from .normalization import PlainText

PERMISSIONS = ROOT / "data/gmail/enrichment.json"
LOCK = Lock()
READY = {}


def permission(fields):
    if not PERMISSIONS.is_file():
        raise SourceFailure("not_permitted")
    try:
        rules = json.loads(PERMISSIONS.read_bytes())
        rule = rules.get(fields.get("application_url")) or rules.get(fields.get("original_url"))
        if not rule or rule["allowed"] is not True or not rule["permission"].strip():
            raise SourceFailure("not_permitted")
        endpoint = rule["endpoint"]
        parts = urlsplit(endpoint)
        host = parts.hostname
        if (not safe_url(endpoint) or platform(host) or host != rule["host"] or parts.fragment
                or host.endswith((".linkedin.cn", ".lnkd.in"))
                or any(s in host.split(".") for s in ("linkedin", "indeed", "glassdoor", "lnkd"))):
            raise SourceFailure("unapproved_url")
        config = SourceConfig(source_name="employer", host=host, interval=rule["interval"],
                              attempts=2, deadline=40)
        if rule.get("format", "json") not in {"json", "jsonld"}:
            raise SourceFailure("permission_config")
        return endpoint, config, rule.get("format") == "jsonld"
    except (ValueError, KeyError, TypeError, AttributeError, OSError):
        raise SourceFailure("permission_config") from None


class JobPage(HTMLParser):
    """Only take structured data from a single-job page, never execute page content."""

    def __init__(self):
        super().__init__()
        self.collect = False
        self.jobs = []

    def handle_starttag(self, tag, attrs):
        self.collect = tag == "script" and dict(attrs).get("type") == "application/ld+json"

    def handle_endtag(self, tag):
        self.collect = False

    def handle_data(self, data):
        if self.collect:
            value = json.loads(data)
            for item in value if isinstance(value, list) else [value]:
                if isinstance(item, dict) and item.get("@type") == "JobPosting":
                    self.jobs.append(item)


def enrich(engine, lead_id, transport=None):
    fields = row(engine, lead_id)["fields"]
    endpoint, config, page = permission(fields)
    if transport is not None and not isinstance(transport, http.MockTransport):
        raise SourceFailure("invalid_transport")
    if transport is None:
        try:
            addresses = socket.getaddrinfo(config.host, 443, type=socket.SOCK_STREAM)
            if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
                raise SourceFailure("non_public_host")
        except OSError:
            raise SourceFailure("dns_failed") from None
    with LOCK, transport or http.HTTPTransport(trust_env=False) as network:
        fetch = Fetcher(config, network, approved_url=endpoint)
        fetch.ready = max(fetch.ready, READY.get(config.host, 0))
        try:
            result = fetch.get_json(endpoint, page=page)
            if page:
                parser = JobPage()
                parser.feed(result.decode("utf-8"))
                parser.close()
                if len(parser.jobs) != 1:
                    raise SourceFailure("ambiguous_page")
                result = parser.jobs[0]
                employer = result.get("hiringOrganization")
                if isinstance(employer, dict):
                    result["company_name"] = employer.get("name")
        except (ValueError, RecursionError):
            raise SourceFailure("invalid_page") from None
        finally:
            READY[config.host] = fetch.ready
    if not isinstance(result, dict) or result.get("error") or not isinstance(result.get("description"), str):
        raise SourceFailure("missing_description")
    parser = PlainText()
    parser.feed(result["description"])
    parser.close()
    description = "".join(parser.parts).strip()
    if not description:
        raise SourceFailure("missing_description")
    changes = {"description": description}
    for key in ("title", "company_name", "location", "language"):
        if not fields.get(key) and isinstance(result.get(key), str):
            changes[key] = result[key]
    return promote(engine, lead_id, changes, report())
