"""Two local, read-only-in-use copies of candidate-supplied CVs."""
from hashlib import sha256
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

from app.settings import ROOT

DIRECTORY = ROOT / "data/cvs"
LOCALES = ("fr-CA", "en-CA")
LIMIT = 12 * 1024 * 1024
DOCUMENT = r"(?:cv|résumé|resume|curriculum vit[aæ]e?)"
LANGUAGE = r"(english|anglais|french|français)"
REQUIREMENT = re.compile(
    rf"\b{DOCUMENT}\s+(?:(?:must be|doit être|rédigé|submitted|written|fourni|soumis)\s+){{0,2}}(?:in |en )?{LANGUAGE}\b"
    rf"|\b{LANGUAGE}\s+{DOCUMENT}\b", re.I)


def select(job):
    choices = {"en-CA" if (a or b).casefold() in {"english", "anglais"} else "fr-CA"
               for a, b in REQUIREMENT.findall(job["description"])}
    pair = rf"{LANGUAGE}\s*(?:/|and|or|et|ou)\s*{LANGUAGE}"
    if choices and re.search(rf"\b(?:{DOCUMENT}\s+(?:in |en )?{pair}|{pair}\s+{DOCUMENT})\b",
                             job["description"], re.I):
        choices = set(LOCALES)
    if len(choices) == 1:
        return choices.pop(), False
    return ("en-CA" if job.get("locale") == "en-CA" else "fr-CA"), len(choices) > 1


def path(locale):
    if locale not in LOCALES:
        raise ValueError("invalid_locale")
    target = DIRECTORY / (locale + ".pdf")
    if target.resolve() != target:
        raise ValueError("invalid_cv_path")
    return target


def validate(data):
    if (len(data) > LIMIT or not re.match(rb"%PDF-(?:1\.[0-7]|2\.0)\s", data)
            or not data.rstrip().endswith(b"%%EOF") or b" obj" not in data or b"endobj" not in data):
        raise ValueError("invalid_pdf")


def register(locale, data):
    validate(data)
    target = path(locale)
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=target.parent, delete=False) as file:
        file.write(data)
    temp = Path(file.name)
    try:
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)


def fingerprint(locale):
    try:
        with path(locale).open("rb") as file:
            data = file.read(LIMIT + 1)
        validate(data)
        return sha256(data).hexdigest()
    except (OSError, ValueError):
        return None
