"""Deterministic field matching for the single, local practice form."""

from collections import Counter
from html import escape
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from app.settings import ROOT

REGISTRY = ROOT / "data" / "application-answers.json"
LABELS = {
    "name": ("Nom complet", "Full name", "text"),
    "email": ("Courriel", "Email", "email"),
    "phone": ("Téléphone", "Phone number", "tel"),
    "city": ("Ville", "City", "text"),
    "province": ("Province", "Province", "select"),
    "education": ("Formation", "Education", "textarea"),
    "history": ("Expérience professionnelle", "Employment history", "textarea"),
    "skills": ("Compétences techniques", "Technical skills", "textarea"),
    "languages": ("Maîtrise des langues", "Language proficiency", "text"),
    "availability": ("Disponibilité", "Availability", "text"),
    "salary": ("Attentes salariales", "Salary expectations", "text"),
    "arrangement": ("Mode de travail souhaité", "Preferred work arrangement", "radio"),
    "letter": ("Lettre de présentation", "Cover letter", "textarea"),
    "cv": ("CV", "Résumé", "file"),
    "question": ("Question complémentaire", "Additional question", "text"),
    "agreement": ("Je confirme l’exactitude des réponses", "I certify the answers are accurate", "checkbox"),
}
ANSWERS = set(LABELS) - {"letter", "cv", "question", "agreement"}
OPTIONS = {
    "province": "AB BC MB NB NL NS NT NU ON PE QC SK YT".split(),
    "arrangement": ["remote", "hybrid", "onsite"],
}
DESTINATION = "http://127.0.0.1/jobHunt-practice/"


def validate(values):
    if not isinstance(values, dict) or values.keys() - ANSWERS:
        raise ValueError("unsupported_answer")
    for key, value in values.items():
        if (not isinstance(value, str) or not value.strip() or len(value) > 4000
                or key in OPTIONS and value not in OPTIONS[key]):
            raise ValueError("invalid_answer")
    return values


def answers():
    if not REGISTRY.exists():
        return {}
    with REGISTRY.open(encoding="utf-8") as file:
        record = json.load(file)
    if not isinstance(record, dict) or record.get("confirmed") is not True:
        raise ValueError("not_confirmed")
    return validate(record.get("answers"))


def save_answers(values):
    validate(values)
    REGISTRY.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", dir=REGISTRY.parent, encoding="utf-8", delete=False) as file:
        json.dump(dict(confirmed=True, answers=values), file)
    Path(file.name).replace(REGISTRY)


def resolve(label, kind):
    matches = [key for key, (fr, en, field_type) in LABELS.items()
               if label.strip().casefold() in {fr.casefold(), en.casefold()} and field_type == kind]
    return matches[0] if len(matches) == 1 else None


def match(fields, values):
    """Match exact labels, control types and allowed options. Never guess."""
    keys = [resolve(f["label"], f["kind"]) for f in fields]
    counts = Counter(keys)
    filled, missing = {}, []
    for field, key in zip(fields, keys):
        value = values.get(key)
        if (not key or key in {"question", "agreement"} or counts[key] != 1
                or not value or field.get("disabled") or field.get("occupied")
                or (key in OPTIONS and (value not in OPTIONS[key] or value not in field["options"]))):
            missing.append(key or "unknown")
        else:
            filled[key] = value
    return filled, list(dict.fromkeys(missing))


def markup(locale, title, company, has_cv):
    en = locale == "en-CA"
    warning = "Practice only · Nothing is sent" if en else "Simulation · Aucun envoi"
    html = [f"""<!doctype html><html lang="{locale}"><meta charset="utf-8">
    <title>JobHunt · {warning}</title>
    <style>body{{margin:30px auto;max-width:760px;padding:0 24px;color:#183546;font:16px/1.5 system-ui}}
    b{{color:#106859}}fieldset{{margin:12px 0;border:1px solid #cbd9de;border-radius:10px}}
    input:not([type=radio],[type=checkbox]),textarea,select{{font:inherit;width:100%;box-sizing:border-box;padding:8px}}
    textarea{{min-height:84px}}#letter{{min-height:310px}}label{{margin-right:15px}}</style>
    <b>JobHunt · {warning}</b><h1>{escape(title)}</h1><p>{escape(company)}</p>
    <form id="practice" autocomplete="off">"""]
    for key, labels in LABELS.items():
        label, kind = labels[en], labels[2]
        html.append(f"<fieldset><legend>{label}</legend>")
        if kind == "select":
            html.append('<select id="province"><option value=""></option>' +
                        "".join(f"<option>{v}</option>" for v in OPTIONS[key]) + "</select>")
        elif kind == "radio":
            names = ("Remote","Hybrid","On site") if en else ("Télétravail","Hybride","Sur place")
            for value, name in zip(OPTIONS[key], names):
                html.append(f'<label><input name="{key}" value="{value}" type="radio">{name}</label>')
        elif kind == "textarea":
            html.append(f'<textarea id="{key}"></textarea>')
        else:
            disabled = "disabled" if kind == "file" and not has_cv else ""
            html.append(f'<input type="{kind}" id="{key}" {disabled}>')
        html.append("</fieldset>")
    return "".join(html) + f"</form><b>{warning}</b></html>"


def open_local(context, destination, locale, title, company, values):
    """Serve the exact trusted fixture from memory with no network fallback."""
    if locale not in ("fr-CA", "en-CA") or destination != DESTINATION + locale:
        raise ValueError("unapproved_destination")
    body = markup(locale, title, company, bool(values.get("cv")))

    def intercept(route):
        if route.request.url == destination and route.request.method == "GET":
            route.fulfill(status=200, content_type="text/html; charset=utf-8", body=body,
                          headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; "
                                   "form-action 'none'; base-uri 'none'; frame-ancestors 'none'"})
        else:
            route.abort()

    context.route("**/*", intercept)
    page = context.new_page()
    page.set_default_timeout(5000)
    page.goto(destination)
    if (page.url != destination or page.locator("form").count() != 1
            or page.locator("script,iframe,[action],[formaction],[type=password],button,[type=submit]").count()):
        raise ValueError("unverified_form")
    groups = page.locator("form#practice > fieldset")
    fields = groups.evaluate_all("""groups => groups.map(group => {
        const input = group.querySelector('input,select,textarea');
        return {label:group.querySelector('legend').textContent,
                kind:input.tagName==='SELECT'?'select':input.type,
                options:Array.from(group.querySelectorAll('option,input[type=radio]'),o=>o.value),
                disabled:input.disabled, occupied:input.type==='radio'?input.checked:!!input.value};
    })""")
    filled, missing = match(fields, values)
    for index, field in enumerate(fields):
        key = resolve(field["label"], field["kind"])
        if key not in filled:
            continue
        control = groups.nth(index).locator("input,textarea,select")
        value = filled[key]
        if key == "cv":
            control.set_input_files(value)
        elif key == "province":
            control.select_option(value)
        elif key == "arrangement":
            groups.nth(index).locator(f'input[value="{value}"]').check()
        else:
            control.fill(value)
    return page, list(filled), missing
