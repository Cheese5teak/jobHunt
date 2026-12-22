from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

Text = Annotated[str, Field(min_length=1)]
Locale = Literal["fr-CA", "en-CA"]
Amount = Annotated[int, Field(ge=0)]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True,
                              hide_input_in_errors=True)


class Fact(Record):
    id: Text
    source: Text
    text: Text
    skills: list[Text]
    kind: Literal["professional", "internship", "academic", "education",
                  "listed", "explicit_gap", "unspecified"] = "unspecified"
    start_date: date | None = None
    end_date: date | None = None


class Privacy(Record):
    contact_details: Text
    employment_motivation: Text


class Profile(Record):
    name: Text
    profile_version: Text
    current_employer: Text | None = None
    verification_status: Text
    verified_fact_ids: list[Text] = Field(default_factory=list)
    sources: dict[Text, Text] = Field(min_length=1)
    links: dict[Text, HttpUrl]
    facts: list[Fact] = Field(min_length=1)
    unconfirmed: list[Text]
    privacy: Privacy

    @model_validator(mode="after")
    def unique_facts(self):
        if len({fact.id for fact in self.facts}) != len(self.facts):
            raise ValueError("Duplicate fact ID")
        if not set(self.verified_fact_ids) <= {fact.id for fact in self.facts}:
            raise ValueError("Unknown verified fact ID")
        return self


class Location(Record):
    region: Text
    province: Text
    country: Text


class Compensation(Record):
    currency: Literal["CAD"]
    target_minimum_base_salary: Amount
    allow_unknown_salary: bool


class Employment(Record):
    preferred_type: Text
    allow_contract: bool
    current_contract_end: Text | None = None
    private_reason: Text | None = None


class Languages(Record):
    default: Locale = "fr-CA"
    supported: list[Locale]
    french_proficiency: Text
    english_proficiency: Text
    generate_bilingual_letters: bool

    @model_validator(mode="after")
    def bilingual(self):
        if sorted(self.supported) != ["en-CA", "fr-CA"]:
            raise ValueError("Both Canadian locales must appear once")
        return self


class Experience(Record):
    min: Amount
    max: Amount

    @model_validator(mode="after")
    def ordered(self):
        if self.min > self.max:
            raise ValueError("Invalid experience range")
        return self


class Search(Record):
    urgency: Text
    weekly_hours: int = Field(gt=0, le=168)
    weekly_application_target: int = Field(gt=0)
    exclude_current_employer: bool
    preferred_experience_years: Experience
    role_terms: list[Text] = Field(default_factory=lambda: [
        "developer", "développeur", "développeuse", "programmeur", "programmer", "logiciel",
        "software", "full stack", "fullstack", "backend", "back end", "frontend", "front end",
        "erp", "enterprise applications", "applications d’entreprise", ".net", "integration", "intégration",
    ])


class Budget(Record):
    currency: Literal["CAD"]
    preferred_monthly_cost: Amount
    maximum_monthly_cost: Amount = Field(le=100)

    @model_validator(mode="after")
    def within_limit(self):
        if self.preferred_monthly_cost > self.maximum_monthly_cost:
            raise ValueError("Preferred budget exceeds limit")
        return self


class Automation(Record):
    auto_discover: bool
    auto_evaluate: bool
    auto_generate_documents: bool
    require_submission_approval: bool
    require_outreach_approval: bool
    allow_automated_submission: bool

    @model_validator(mode="after")
    def check_approval(self):
        if (self.allow_automated_submission or not self.require_submission_approval
                or not self.require_outreach_approval):
            raise ValueError("Manual approval required")
        return self


class Preferences(Record):
    location: Location
    compensation: Compensation
    employment: Employment
    work_arrangements: list[Text] = Field(min_length=1)
    languages: Languages
    search: Search
    budget: Budget
    automation: Automation


class JobRecord(Record):
    company_id: int = Field(gt=0)
    source: Text
    external_id: Text | None = None
    source_url: HttpUrl
    canonical_url: HttpUrl
    title: Text
    description: Text
    locale: Locale | Literal["bilingual"] | None = None
    location: Text | None = None
    salary_min: Amount | Annotated[float, Field(ge=0, allow_inf_nan=False)] | None = None
    salary_max: Amount | Annotated[float, Field(ge=0, allow_inf_nan=False)] | None = None
    currency: str | None = Field(default=None, pattern="^[A-Z]{3}$")
    employment_type: Text | None = None
    posted_at: datetime | date | None = None
    discovered_at: datetime
    last_seen_at: datetime
    content_hash: Text
    fingerprint: Text

    @model_validator(mode="after")
    def check_ranges(self):
        if self.salary_min is not None or self.salary_max is not None:
            if not self.currency:
                raise ValueError("Salary requires currency")
            if self.salary_max is not None and self.salary_max < (self.salary_min or 0):
                raise ValueError("Invalid salary range")
        try:
            if self.last_seen_at < self.discovered_at:
                raise ValueError("Invalid observation times")
        except TypeError:
            raise ValueError("Inconsistent time zones") from None
        return self
