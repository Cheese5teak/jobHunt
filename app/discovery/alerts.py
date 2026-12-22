"""Parse selected Gmail alerts locally. No remote images or link resolution."""

from email import policy
from email.parser import BytesParser
from html.parser import HTMLParser
import re
from urllib.parse import parse_qs, urlsplit

from .identity import canonicalize, digest
from .normalization import compact, key

DOMAINS = {"linkedin": ("linkedin.com",), "indeed": ("indeed.com", "indeed.ca"),
           "glassdoor": ("glassdoor.com", "glassdoor.ca")}
ALERT = re.compile(r"\b(jobs?|emplois?|postes?|offres?|alertes?|alerts?|opportunities|opportunités)\b", re.I)


def platform(host):
    for name, domains in DOMAINS.items():
        if any(host == d or host.endswith("." + d) for d in domains):
            return name


def sender(address, subject):
    from email.utils import parseaddr
    addr = parseaddr(address)[1]
    if re.search(r"password|security|sign.in|verification code|application (?:received|submitted|update)|"
                 r"candidature (?:reçue|envoyée)|mot de passe|désabonnement", subject, re.I):
        return None
    if "@" in addr and ALERT.search(subject):
        return platform(addr.rsplit("@", 1)[1].lower())


def safe_url(value):
    try:
        canonicalize(value)
        url = urlsplit(value)
        if (url.scheme == "https" and url.port in (None, 443) and
                re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", url.hostname)
                and not url.hostname.endswith((".localhost", ".local", ".internal"))):
            return value
    except (ValueError, TypeError):
        pass


def describe(fields):
    """Report only what the URL host establishes. An external link is not permission."""
    def kind(name):
        link = fields.get(name)
        if not link:
            return "missing"
        if not safe_url(link):
            return "unsafe"
        return "board" if platform(urlsplit(link).hostname) else "external_unverified"

    return dict(listing_kind=kind("original_url"), application_kind=kind("application_url"),
                missing=[k for k in ("title", "company_name", "location", "language", "salary",
                                     "original_url", "application_url", "description") if not fields.get(k)])


def identity(fields, source, mid, index):
    url = fields.get("original_url")
    if not url:
        return digest([source, mid, index])
    parts = urlsplit(url)
    provider = platform(parts.hostname)
    if provider == "linkedin":
        match = re.search(r"/jobs/view/(?:[^/?]+-)?(\d+)", parts.path)
        if match:
            return digest([provider, match[1]])
    for field in {"indeed": ("jk", "vjk"), "glassdoor": ("jobListingId", "jl")}.get(provider, ()):
        token = parse_qs(parts.query).get(field)
        if token:
            return digest([provider, token[0]])
    return digest(canonicalize(url))


class Cards(HTMLParser):
    def __init__(self):
        super().__init__()
        self.lines = []
        self.href = None
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"style", "script", "head"}:
            self.hidden += 1
        if self.hidden:
            return
        if tag == "a":
            self.href = dict(attrs).get("href")
        if tag in {"br", "p", "div", "tr", "td", "li", "h2", "h3", "a"}:
            self.lines.append("\n")

    def handle_endtag(self, tag):
        if tag in {"style", "script", "head"} and self.hidden:
            self.hidden -= 1
        if self.hidden:
            return
        if tag == "a" and self.href:
            self.lines.append("\t" + self.href + "\n")
            self.href = None
        if tag in {"p", "div", "tr", "td", "li", "h2", "h3"}:
            self.lines.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.lines.append(data.replace("\n", " "))


FIELDS = {
    "title": "title", "job title": "title", "poste": "title", "titre": "title",
    "company": "company_name", "entreprise": "company_name", "employeur": "company_name",
    "location": "location", "lieu": "location", "ville": "location",
    "salary": "salary", "salaire": "salary", "language": "language", "langue": "language",
    "description": "snippet", "snippet": "snippet", "résumé": "snippet",
    "description du poste": "description", "full description": "description", "description complète": "description", "job description": "description",
}
CTA = re.compile(r"^(?:view|see|voir|consulter|afficher|apply|postuler|job url|url|link|lien|application|https?://)", re.I)
LISTING = re.compile(r"jobs?/view|viewjob|/job[s]?/|job-listing|joblisting|/partner/joblisting|[?&](?:jk|jl|vjk)=|/rc/clk|/pagead/clk", re.I)


def cards(body):
    item, extras = {}, []
    for line in body.splitlines() + ["Title:"]:
        line = line.strip()
        if not line:
            continue
        name, sep, value = line.partition(":")
        field = FIELDS.get(key(name)) if sep else None
        match = re.search(r"https?://[^\s<>]+", line)
        url = safe_url(match[0].rstrip(".,)>")) if match else None
        caption = compact(line[:match.start()].strip(" :-\t")) if match else ""
        apply = bool(re.match(r"^(apply|postuler|application|candidature|poser sa candidature)", caption, re.I))
        listing = bool(url and not apply and (LISTING.search(url) or
                       re.match(r"^(url|job url|original url|link|lien|view job|voir le poste)$", caption, re.I)))
        anchor = listing and caption and not CTA.match(caption) and not field
        if ((field == "title" and ("title" in item or "original_url" in item or (not value and item)))
                or (listing and "original_url" in item and url != item["original_url"])):
            yield item
            item = {}
            if not listing or anchor:
                extras = []
        if field:
            if value.strip():
                text = compact(value)
                if field == "description" and (len(text) < 100 or "…" in text or "..." in text
                                               or re.search(r"read more|voir plus|lire la suite", text, re.I)):
                    field = "snippet"
                item[field] = text
            continue
        if apply and url:
            item["application_url"] = url
        elif listing:
            item["original_url"] = url
            if anchor:
                item.setdefault("title", caption)
            if not item.get("title") and len(extras) >= 2:
                group = extras[-3:]
                item["title"], item["company_name"] = group[:2]
                if len(group) == 3:
                    item["location"] = group[2]
            extras = []
        elif not match and not CTA.match(line) and not re.search(r"unsubscribe|désabonner|manage alerts", line, re.I):
            if re.search(r"(?:\$\s*\d|\d\s*\$|\bCAD\s*\d)", line, re.I):
                item["salary"] = compact(line)
            elif "title" in item and ("…" in line or "..." in line):
                item["snippet"] = compact(line)
            elif "title" in item and "company_name" not in item:
                parts = re.split(r"\s+(?:·|•|–|\|)\s+", compact(line), maxsplit=1)
                item["company_name"] = parts[0]
                if len(parts) == 2:
                    item["location"] = parts[1]
            elif "company_name" in item and "location" not in item and not item.get("description"):
                item["location"] = compact(line)
            else:
                extras.append(compact(line))


def parse_message(raw):
    message = BytesParser(policy=policy.default).parsebytes(raw)
    source = sender(str(message.get("From", "")), str(message.get("Subject", "")))
    if not source:
        return None, []
    for kind in ("html", "plain"):
        part = message.get_body(preferencelist=(kind,))
        if part is None or part.is_attachment():
            continue
        body = part.get_content()
        if kind == "html":
            parser = Cards()
            parser.feed(body)
            parser.close()
            body = "".join(parser.lines)
        results = list(cards(body))
        if results:
            return source, results
    return source, []
