from typing import Annotated, Literal

from pydantic import Field, model_validator

from app.ai.schemas import Contract, Identifier

Line = Annotated[str, Field(min_length=1, max_length=480, pattern=r"\S")]
Rating = Annotated[int, Field(ge=0, le=100)]
Match = Literal["direct", "transferable", "unconfirmed", "unmet", "not_applicable"]
Fit = Literal["compatible", "potential", "unknown", "review", "incompatible"]


class Finding(Contract):
    state: Fit
    reason: Identifier
    rating: Rating = 50


class Filters(Contract):
    checks: dict[str, Finding]

    @property
    def excluded(self):
        return any(item.state == "incompatible" for item in self.checks.values())

    @property
    def flags(self):
        return sorted(item.reason for item in self.checks.values() if item.state != "compatible")


class Requirement(Contract):
    id: Identifier
    kind: Literal["required", "preferred", "eligibility"]
    excerpt: Line
    match: Match
    fact_ids: list[Identifier] = Field(max_length=24)
    rationale: Line


class Inference(Contract):
    label: Literal["inference"]
    claim: Line
    excerpt: Line


class Assessment(Contract):
    rating: Rating
    reason: Line
    excerpts: list[Line] = Field(max_length=32)
    fact_ids: list[Identifier] = Field(max_length=24)

    @model_validator(mode="after")
    def grounded(self):
        if self.rating != 50 and not self.excerpts:
            raise ValueError("Non-neutral ratings require evidence")
        return self


class DecoderOutput(Contract):
    title: Line
    language: Literal["fr-CA", "en-CA", "bilingual", "unknown"]
    requirements: list[Requirement] = Field(max_length=32)
    responsibilities: list[Line] = Field(max_length=12)
    inferred_needs: list[Inference] = Field(max_length=8)
    seniority: Line | None
    experience: list[Line] = Field(max_length=8)
    keywords: list[Line] = Field(max_length=32)
    eligibility_uncertainties: list[Line] = Field(max_length=12)
    variant: Literal["dotnet_fullstack", "backend", "ai_automation", "integration", "unknown"]
    questions: list[Line] = Field(max_length=16)
    warnings: list[Line] = Field(max_length=16)
    technical: Assessment
    relevant_experience: Assessment
    growth: Assessment
