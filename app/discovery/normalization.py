from dataclasses import dataclass
from html.parser import HTMLParser
import re
import unicodedata

from .identity import canonicalize, digest
from .schemas import RawJobPosting

VERSION = 1
LOCALES = {**dict.fromkeys(("fr", "fr-ca", "français", "french", "fr-fr"), "fr-CA"),
           **dict.fromkeys(("en", "en-ca", "english", "anglais", "en-us"), "en-CA"),
           "bilingue": "bilingual", "bilingual": "bilingual"}
EMPLOYMENT = {"permanent": "permanent", "emploi permanent": "permanent",
              "temporary": "temporary", "temporaire": "temporary",
              "contract": "contract", "contrat": "contract"}
HOURS = {"full-time": "full-time", "full time": "full-time", "temps plein": "full-time",
         "part-time": "part-time", "part time": "part-time", "temps partiel": "part-time"}
WORK = {"remote": "remote", "télétravail": "remote", "hybrid": "hybrid",
        "hybride": "hybrid", "sur place": "onsite", "on-site": "onsite", "onsite": "onsite"}


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1
        if tag in {"p", "br", "div", "li", "tr"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style"} and self.hidden:
            self.hidden -= 1

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def clean(text: str) -> str:
    return unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n")).strip()


def compact(text: str) -> str:
    return " ".join(clean(text).split())


def key(text: str | None) -> str:
    return compact(text or "").casefold()


def location(text: str | None) -> str | None:
    if not text or key(text) in WORK:
        return None
    result = compact(text)
    for pattern, value in [(r"(?:greater montr[ée]al|grand montr[ée]al)", "Grand Montréal"),
                           ("montr[ée]al", "Montréal"), ("qu[ée]bec", "Québec")]:
        result = re.sub(r"\b" + pattern + r"\b", value, result, flags=re.I)
    return result


@dataclass(frozen=True)
class Normalized:
    company: str
    canonical_url: str
    fields: dict
    content_hash: str
    fingerprint: str


def normalize(raw: RawJobPosting) -> Normalized:
    description = raw.description
    if raw.description_format == "html":
        parser = PlainText()
        parser.feed(description)
        parser.close()
        description = "".join(parser.parts)
    company = compact(raw.company_name)
    employment = key(raw.employment_type)
    fields = dict(title=compact(raw.title), description=clean(description),
                  location=location(raw.location), employment_type=EMPLOYMENT.get(employment),
                  working_hours=HOURS.get(employment),
                  work_arrangement=WORK.get(key(raw.work_arrangement or raw.location)),
                  locale=LOCALES.get(key(raw.language).replace("_", "-")),
                  salary_min=raw.salary_min, salary_max=raw.salary_max,
                  currency=raw.salary_currency.upper() if raw.salary_currency else None,
                  salary_period=key(raw.salary_period) or None,
                  posted_at=raw.posted_at, updated_at=raw.updated_at)
    comparison = [VERSION, key(company), key(raw.title), key(fields["location"]), key(description)]
    content = dict(fields, company=key(company), version=VERSION)
    for name in ("salary_min", "salary_max"):
        number = content[name]
        if isinstance(number, float) and number.is_integer():
            content[name] = int(number)
    for name, original in (("locale", raw.language), ("employment_type", raw.employment_type),
                           ("work_arrangement", raw.work_arrangement)):
        if not fields[name] and original and not (name == "employment_type" and fields["working_hours"]):
            content[name] = key(original)
    return Normalized(company, canonicalize(raw.original_url), fields, digest(content), digest(comparison))
