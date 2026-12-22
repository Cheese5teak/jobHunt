"""A deterministic simulation for exercising the Posting Decoder contract."""

from datetime import date
from decimal import Decimal
import json
import re

from pydantic import HttpUrl

from app.ai.mock_provider import MockProvider
from app.ai.pricing import Configuration, Price
from app.ai.schemas import ModelConfig, Reply, Request
from app.ai.service import AIService
from app.discovery.normalization import key
from app.evaluation.evidence import TRANSFER, terms
from app.evaluation.prefilter import ELIGIBILITY
from app.evaluation.schemas import Assessment, DecoderOutput, Requirement

AGENT = "posting_decoder"
VERSION = "decoder-2"
REQUIRED = re.compile(r"\brequired\b|must have|mandatory|obligatoire|exig[ée]|requis", re.I)
PREFERRED = re.compile(r"preferred|nice to have|atout|souhait", re.I)
YEARS = re.compile(r"\d+\+?\s*(?:ans|years)", re.I)
SENIORITY = re.compile(r"\b(?:junior|senior|sénior|entry.level|débutant|intermediate)\b", re.I)
GROWTH = re.compile(r"\b(?:mentorship|mentorat|training budget|budget de formation)\b", re.I)


def classify(skill, facts):
    word = key(skill)
    direct = [f for f in facts if word in f["skills"]]
    positive = [f for f in direct if f["kind"] != "explicit_gap"]
    if direct and not positive:
        return "unmet", [direct[0]["id"]]
    if len(positive) != len(direct):
        return "unconfirmed", []
    if positive:
        return "direct", [positive[0]["id"]]
    for fact in facts:
        if TRANSFER.get(word) in fact["skills"] and fact["kind"] != "explicit_gap":
            return "transferable", [fact["id"]]
    return "unconfirmed", []


def assessment(rating=50, excerpts=(), ids=(), reason="Insufficient evidence"):
    return Assessment(rating=rating, reason=reason, excerpts=list(excerpts), fact_ids=list(ids))


def simulate(data):
    job, facts = data["posting"], data["facts"]
    lines = [s.strip() for s in job["description"].splitlines() if s.strip()]
    requirements, eligibility, experience, duties, keywords = [], [], [], [], []
    growth = assessment()
    for line in lines:
        if len(line) > 480:
            raise ValueError("oversized_excerpt")
        if ELIGIBILITY.search(line):
            eligibility.append(line)
            requirements.append(Requirement(id=f"r{len(requirements)+1}", kind="eligibility",
                excerpt=line, match="unconfirmed", fact_ids=[], rationale="Human eligibility review"))
            continue
        if re.search(r"\bnot required\b|\bnot mandatory\b|pas (?:obligatoire|requis)", line, re.I):
            continue
        if YEARS.search(line):
            experience.append(line)
        if re.match(r"(responsibilities|responsabilités|duties|mandat)\s*:", line, re.I):
            duties.append(line)
        if GROWTH.search(line):
            growth = assessment(80, [line], reason="Explicit development signal to verify")
        skills = list(terms(line))
        if not skills and YEARS.search(line) and REQUIRED.search(line):
            requirements.append(Requirement(
                id=f"r{len(requirements)+1}", kind="required", excerpt=line,
                match="unconfirmed", fact_ids=[], rationale="Verify duration separately"))
        if len(skills) == 2 and re.search(r"\b(or|ou)\b", line, re.I):
            # A choice is one requirement. Prefer the best evidenced route.
            order = {"direct": 0, "transferable": 1, "unconfirmed": 2, "unmet": 3}
            skills = [min(skills, key=lambda s: order[classify(s, facts)[0]])]
        for skill in skills:
            original = re.search(re.escape(skill), " ".join(line.split()), re.I)
            if original:
                keywords.append(original.group())
            if not (REQUIRED.search(line) or PREFERRED.search(line)):
                continue
            match, ids = classify(skill, facts)
            requirements.append(Requirement(
                id=f"r{len(requirements)+1}", excerpt=line,
                kind="preferred" if PREFERRED.search(line) else "required",
                match=match, fact_ids=ids, rationale=f"Mock skill comparison for {skill}: {match}"))
    technical = assessment()
    relevant = assessment()
    matches = [r for r in requirements if r.kind != "eligibility"]
    if matches:
        anchors = {"direct": 100, "transferable": 70, "unconfirmed": 50, "unmet": 0}
        rating = sum(anchors[r.match] for r in matches) // len(matches)
        ids = sorted({fid for r in matches for fid in r.fact_ids})
        quotes = list(dict.fromkeys(r.excerpt for r in matches))
        technical = assessment(rating, quotes, ids, "Mean of simulated skill anchors")
        for kind, value in (("professional", 90), ("internship", 70)):
            support = [f["id"] for f in facts if f["kind"] == kind and f["id"] in ids]
            if support:
                relevant = assessment(value, quotes, support, f"Relevant {kind} skill signal")
                break
    seniority = SENIORITY.search(job["title"] + "\n" + job["description"])
    skills = {key(k) for k in keywords}
    variant = "unknown"
    for label, signals in [("dotnet_fullstack", {"c#", ".net", "asp.net"}),
                           ("integration", {"erp", "sap"}), ("ai_automation", {"ai", "ia"}),
                           ("backend", {"java", "spring", "api"})]:
        if signals & skills:
            variant = label
            break
    questions = ["Confirm highlighted qualifications and eligibility."] if (
        eligibility or any(r.match != "direct" for r in matches)) else []
    return DecoderOutput(
        title=job["title"], language=job["locale"] or "unknown",
        requirements=requirements, responsibilities=duties, inferred_needs=[],
        seniority=seniority.group() if seniority else None, experience=experience,
        keywords=list(dict.fromkeys(keywords)), eligibility_uncertainties=eligibility,
        variant=variant, questions=questions, warnings=[], technical=technical,
        relevant_experience=relevant, growth=growth)


class DecoderMock(MockProvider):
    def generate(self, request: Request) -> Reply:
        self.calls += 1
        try:
            output = simulate(json.loads(request.task_input)["data"]).model_dump(mode="json")
        except ValueError:
            output = None
        return Reply(provider="mock", model=request.config.model, output=output,
                     usage={"input_tokens": 100, "output_tokens": 50})


def mock_service(engine, settings, *, provider=None, model="decoder-mock-1", agents=(AGENT,)):
    config = ModelConfig(provider="mock", model=model, max_input_tokens=65536,
                         max_output_tokens=16384)
    price = Price(provider="mock", model=model, currency="CAD", input_per_million=Decimal("1"),
                  output_per_million=Decimal("1"), verified_on=date(2025, 1, 1),
                  source=HttpUrl("https://synthetic.invalid/mock"))
    return AIService(engine, settings, Configuration(models={agent: config for agent in agents}, prices=(price,)),
                     provider or DecoderMock())
