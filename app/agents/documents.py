"""Deterministic, evidence-bound document drafts for the local mock provider."""

from typing import Literal

from pydantic import Field, field_validator

from app.ai.schemas import Contract, Identifier
from app.discovery.normalization import key
from app.evaluation.evidence import SKILLS
from app.schemas import Locale

AGENTS = ("resume_tailor", "cover_letter_engine")
VERSION = "documents-mock-2"
LABELS = {
    "professional": ("Expérience professionnelle", "Professional experience"),
    "internship": ("Stage", "Internship"),
    "academic": ("Travaux universitaires", "Academic work"),
    "education": ("Formation", "Education"),
    "listed": ("Compétences déclarées", "Listed skills"),
    "unspecified": ("Contexte à confirmer", "Context to confirm"),
}
SKILL_NAMES = {key(skill): skill for skill in SKILLS}


class Draft(Contract):
    locale: Locale
    kind: Literal["resume", "letter"]
    body: str = Field(min_length=1)
    fact_ids: list[Identifier]

    @field_validator("body")
    @classmethod
    def check_length(cls, value, info):
        if info.data.get("kind") == "letter" and len(value.split()) >= 160:
            raise ValueError("letter_too_long")
        return value


def select_facts(decoded, facts):
    # Preserve required-before-preferred order and cite the actual transferable skill.
    selected = {}
    by_id = {f["id"]: f for f in facts}
    for req in sorted(decoded.requirements, key=lambda r: r.kind == "preferred"):
        if req.match in {"direct", "transferable"}:
            for fid in req.fact_ids:
                selected[fid] = by_id[fid]
    # A posting may list technologies without labelling them as required.
    keywords = {key(k) for k in decoded.keywords}
    gaps = {s for f in facts if f["kind"] == "explicit_gap" for s in f["skills"]}
    for fact in facts:
        if fact["kind"] != "explicit_gap" and (set(fact["skills"]) & keywords) - gaps:
            selected.setdefault(fact["id"], fact)
    return [dict(f, skills=[SKILL_NAMES[s] for s in f["skills"] if s not in gaps])
            for f in selected.values() if set(f["skills"]) - gaps and f["kind"] in LABELS]


def resume(role, facts, locale, *, statements=None):
    en = locale == "en-CA"
    lines = [("Target role" if en else "Poste visé") + " — " + role]
    if not facts:
        lines.append("Evidence to confirm" if en else "Éléments à confirmer")
    for fact in facts:
        dates = " – ".join(fact.get(k, "") for k in ("start_date", "end_date"))
        label = LABELS[fact["kind"]][en]
        if fact.get("start_date") and fact.get("end_date"):
            label += " · " + dates
        skills = ", ".join(fact["skills"])
        statement = (statements or {}).get(fact["id"])
        detail = f"{statement}\n  {skills}" if statement else skills
        lines.append(f"{label}\n• {detail} [{fact['id']}]")
    return Draft(locale=locale, kind="resume", body="\n\n".join(lines),
                 fact_ids=[f["id"] for f in facts])


def letter(role, facts, locale, *, verified, bilingual=False):
    en = locale == "en-CA"
    lines = (["Dear Hiring Team,", f"I am applying for the position of {role}."]
             if en else ["Madame, Monsieur,", f"Je vous présente ma candidature au poste de {role}."])
    selected = [f for f in facts if f["kind"] in {"professional", "internship", "academic", "education"}][:2]
    context = {
        "professional": ("Dans mon travail", "In my professional work"),
        "internship": ("Pendant mon stage", "During my internship"),
        "academic": ("Dans mes travaux universitaires", "In my academic work"),
        "education": ("Dans le cadre de ma formation", "During my studies"),
    }
    notes = []
    for fact in selected:
        intro = context[fact["kind"]][en]
        skills = (" and " if en else " et ").join(fact["skills"][:2])
        if fact["id"] not in verified:
            context_label = LABELS[fact["kind"]][en].lower()
            notes.append(f"{context_label} · {skills} [{fact['id']}]")
            continue
        phrase = "I worked with" if en else "j’ai utilisé"
        if fact["kind"] == "education":
            phrase = "I studied" if en else "j’ai étudié"
        lines.append(f"{intro}, {phrase} {skills}. [{fact['id']}]")
    if bilingual:
        lines.append("I can work in both French and English." if en else
                     "Je peux travailler en français comme en anglais.")
    if en:
        lines.extend(["I would welcome a conversation about your team’s priorities for this role "
                      "and how I could contribute. Thank you for considering my application.", "Sincerely,"])
    else:
        lines.extend(["J’aimerais discuter avec vous des priorités de votre équipe et de la façon dont "
                      "je pourrais y contribuer. Je vous remercie de l’attention portée à ma candidature.",
                      "Cordialement,"])
    if notes:
        heading = "Review only — verify before citing" if en else "Révision seulement — à vérifier avant de citer"
        lines.insert(0, heading + "\n" + "\n".join(notes))
    return Draft(locale=locale, kind="letter", body="\n\n".join(lines),
                 fact_ids=[f["id"] for f in selected])
