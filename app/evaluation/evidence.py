"""Bounded fact projection and local evidence checks."""

import re

from app.discovery.identity import digest
from app.discovery.normalization import compact, key
from app.schemas import Profile
from .schemas import DecoderOutput

# Keep arbitrary profile prose and unrelated skills out of a mock task.
SKILLS = ("C#", ".NET", "ASP.NET", "Java", "Spring", "Python", "SQL", "PostgreSQL",
          "JavaScript", "TypeScript", "React", "Angular", "Node.js", "C++", "ERP",
          "SAP", "API", "REST", "Git", "Docker", "Kubernetes", "Azure DevOps",
          "Azure", "AWS", "AI", "IA", "Power Automate", "machine learning",
          "informatique", "computer science", "software engineering", "génie logiciel")
TRANSFER = {"java": "c#", "c#": "java"}


class EvidenceError(ValueError):
    pass


def terms(text):
    normalized = key(text)
    for skill in SKILLS:
        word = key(skill)
        pattern = r"(?<![\w-])" + re.escape(word) + r"(?!\w)"
        if word == "azure":
            pattern += r"(?! devops)"
        if re.search(pattern, normalized):
            yield skill


def context(profile: Profile, job):
    wanted = {key(s) for s in terms(job["title"] + "\n" + job["description"])}
    wanted.update(TRANSFER[s] for s in list(wanted) if s in TRANSFER)
    selected, hashes, sources = [], [], {}
    for fact in sorted(profile.facts, key=lambda f: f.id):
        skills = sorted({key(s) for s in fact.skills if key(s) in wanted})
        if not skills or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}", fact.id):
            continue
        if len(selected) == 24:
            raise EvidenceError("context_limit")
        item = dict(id=fact.id, skills=skills, kind=fact.kind)
        for field in ("start_date", "end_date"):
            if getattr(fact, field):
                item[field] = getattr(fact, field).isoformat()
        selected.append(item)
        hashes.append(digest(fact.model_dump(mode="json")))
        sources[fact.id] = fact.source
    return selected, digest([profile.profile_version, hashes]), sources


def validate(output: DecoderOutput, job, facts, sources):
    supplied = {f["id"]: f for f in facts}
    used = set()
    title, body = compact(job["title"]), compact(job["description"])
    if compact(output.title) != title or output.language != (job["locale"] or "unknown"):
        raise EvidenceError("posting_metadata")

    def check_quote(quote):
        snippet = compact(quote)
        if not snippet or (snippet not in body and snippet not in title):
            raise EvidenceError("unsupported_excerpt")

    def references(ids):
        if len(set(ids)) != len(ids) or any(i not in supplied or i not in sources for i in ids):
            raise EvidenceError("unknown_fact")
        used.update(ids)

    ids = set()
    for req in output.requirements:
        if req.id in ids:
            raise EvidenceError("duplicate_requirement")
        ids.add(req.id)
        check_quote(req.excerpt)
        references(req.fact_ids)
        if req.kind == "eligibility" and req.match != "unconfirmed":
            raise EvidenceError("eligibility_requires_review")
        if req.kind == "required" and req.match == "not_applicable":
            raise EvidenceError("mandatory_not_applicable")
        if req.match in {"direct", "transferable", "unmet"} and not req.fact_ids:
            raise EvidenceError("missing_support")
        for fid in req.fact_ids:
            fact = supplied[fid]
            if (req.match == "unmet") != (fact["kind"] == "explicit_gap"):
                raise EvidenceError("unsupported_gap")
            if req.match in {"direct", "unmet"}:
                if not set(fact["skills"]) & {key(s) for s in terms(req.excerpt)}:
                    raise EvidenceError("skill_mismatch")
    for item in output.inferred_needs:
        check_quote(item.excerpt)
    for excerpt in [*output.keywords, *output.responsibilities, *output.experience,
                    *output.eligibility_uncertainties]:
        check_quote(excerpt)
    if output.seniority:
        check_quote(output.seniority)
    for dimension in ("technical", "relevant_experience", "growth"):
        assessment = getattr(output, dimension)
        references(assessment.fact_ids)
        for excerpt in assessment.excerpts:
            check_quote(excerpt)
        if dimension != "growth" and assessment.rating != 50 and not assessment.fact_ids:
            raise EvidenceError("unsupported_rating")
        if dimension == "relevant_experience" and assessment.rating > 50:
            if not any(supplied[i]["kind"] in {"professional", "internship"}
                       for i in assessment.fact_ids):
                raise EvidenceError("unverified_experience")
    return {i: sources[i] for i in sorted(used)}
