"""Conservative checks on accepted metadata. Missing facts never imply a negative."""

import re

from app.discovery.normalization import EMPLOYMENT, WORK, key, location
from app.schemas import Preferences, Profile
from .schemas import Filters, Finding

ELIGIBILITY = re.compile(
    r"clearance|work permit|work auth|authorized to work|eligible to work|citizen|residen(?:cy|t)"
    r"|registration|licensed engineer|p\.?eng\b|minimum age|years old|age of|18\+|security check"
    r"|habilitation|cote de sécurité|permis de travail|droit de travailler|autorisé.{0,8}travailler"
    r"|citoyenneté|résiden|inscription|ordre des ingénieurs|\boiq\b|âge|ans ou plus", re.I)
RESTRICTION = re.compile(
    r"\bonly\b(?!\s+(?:one|two|\d+)\s+of\b)|must (?:live|reside|be based)|exclud(?:es|ing)|not (?:in|available)"
    r"|uniquement|seulement|doit (?:habiter|résider)|sauf|à l.exclusion", re.I)


def finding(state, reason, rating=50):
    return Finding(state=state, reason=reason, rating=rating)


def compensation(job, goal):
    low, high = job["salary_min"], job["salary_max"]
    period = key(job["salary_period"])
    if low is None and high is None:
        return finding("unknown", "salary_unknown")
    if job["currency"] != goal.currency:
        return finding("review", "currency_unconfirmed")
    # Explicit base-period metadata or an annual range labelled with matching
    # amounts on a single unambiguous base-pay line.
    confirmed = period in {"annual_base", "annual base", "base salary per year", "base annuelle"}
    if period in {"year", "annual", "yearly", "an", "annuel"}:
        for line in job["description"].splitlines():
            if not re.match(r"^\s*(?:annual )?(?:base salary|base pay|salaire de base)\b", line, re.I):
                continue
            if re.search(r"bonus|total|prime|hour|heure|equity|commission|USD", line, re.I):
                continue
            amounts = re.findall(r"\d+(?:[ ,\u00a0]\d{3})*", line)
            numbers = [int(re.sub(r"\D", "", x)) for x in amounts if len(x) <= 18]
            if low is not None and high is not None and numbers == [low, high]:
                confirmed = True
    if not confirmed:
        return finding("review", "annual_base_unconfirmed")
    target = goal.target_minimum_base_salary
    if high is not None and high < target:
        return finding("incompatible", "below_target", 0)
    if low is None or low < target:
        return finding("review", "salary_clarification")
    return finding("compatible", "base_meets_target", 100)


def geography(job, prefs):
    place = key(location(job["location"]))
    region = key(location(prefs.location.region))
    province = key(location(prefs.location.province))
    arrangement = job["work_arrangement"]
    accepted = {WORK.get(key(value), key(value)) for value in prefs.work_arrangements}
    if arrangement and arrangement not in accepted:
        return finding("review", "arrangement_unconfirmed")
    if RESTRICTION.search(job["description"]) or RESTRICTION.search(place):
        return finding("review", "geographic_restriction")
    if not place:
        if arrangement == "remote":
            return finding("review", "remote_region_unknown")
        return finding("unknown", "location_unknown")
    local = {region}
    if region in {"grand montréal", "montréal", "région du grand montréal"}:
        local.update({"montréal", "grand montréal"})
    parts = [item.strip() for item in place.split(",")]
    allowed = {province, key(prefs.location.country)}
    if province in {"qc", "québec"}:
        allowed.update({"qc", "québec"})
    if key(prefs.location.country) in {"canada", "ca"}:
        allowed.update({"ca", "canada"})
    if parts[0] in local and all(x in allowed for x in parts[1:]):
        return finding("compatible", "region_matches", 100)
    return finding("review", "location_needs_review")


def evaluate_filters(job, profile: Profile, prefs: Preferences) -> Filters:
    checks = {"compensation": compensation(job, prefs.compensation),
              "location": geography(job, prefs)}
    if prefs.search.exclude_current_employer:
        if not profile.current_employer:
            checks["employer"] = finding("review", "current_employer_unknown")
        elif key(job["company"]) == key(profile.current_employer):
            checks["employer"] = finding("incompatible", "excluded_employer", 0)
    kind = job["employment_type"]
    preferred = key(prefs.employment.preferred_type)
    if not kind:
        checks["stability"] = finding("unknown", "permanence_unknown")
    elif kind == "contract" and not prefs.employment.allow_contract:
        checks["stability"] = finding("review", "contract_outside_preference", 25)
    elif kind == EMPLOYMENT.get(preferred, preferred):
        checks["stability"] = finding("compatible", "employment_preferred", 100)
    else:
        checks["stability"] = finding("potential", "other_employment", 60)
    locale = job["locale"]
    supported = prefs.languages.supported
    if locale in supported or (locale == "bilingual" and {"fr-CA", "en-CA"} <= set(supported)):
        checks["language"] = finding("compatible", "posting_locale_supported", 100)
    else:
        checks["language"] = finding("unknown", "language_unknown")
    content = job["title"] + "\n" + job["description"]
    if ELIGIBILITY.search(content):
        checks["eligibility"] = finding("review", "verify_eligibility")
    if job.get("disputed"):
        checks["sources"] = finding("review", "source_conflict")
    years = re.findall(r"\b(\d{1,2})\+?\s*(?:years|ans)\b", content, re.I)
    if (re.search(r"\b(senior|sénior|principal|staff|lead)\b", job["title"], re.I)
            or any(int(n) > prefs.search.preferred_experience_years.max for n in years)):
        checks["seniority"] = finding("review", "experience_review")
    elif not years and not re.search(r"\b(junior|entry.level|débutant)\b", job["title"], re.I):
        checks["seniority"] = finding("unknown", "seniority_unknown")
    return Filters(checks=checks)
