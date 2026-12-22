from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, JsonValue, SerializeAsAny, model_validator

Agent = Literal["application_tracker", "career_strategist", "cover_letter_engine",
                "interview_simulator", "posting_decoder", "resume_tailor",
                "salary_talk_script", "warm_outreach_kit"]
Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,95}$")]
TokenLimit = Annotated[int, Field(gt=0, le=10_000_000)]


class Contract(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True,
                              hide_input_in_errors=True, allow_inf_nan=False)


class Status(StrEnum):
    SUCCESS = "success"
    INVALID = "invalid_output"
    REFUSED = "refused"
    TIMEOUT = "timeout"
    TRANSIENT = "transient_failure"
    CONFIG = "configuration_failure"
    BUDGET = "budget_exceeded"
    UNKNOWN = "reconciliation_required"


class Usage(Contract):
    input_tokens: int = Field(ge=0, le=100_000_000)
    output_tokens: int = Field(ge=0, le=100_000_000)
    cached_input_tokens: int | None = Field(default=None, ge=0)
    cache_write_tokens: int | None = Field(default=None, ge=0)
    reasoning_tokens: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def subset(self):
        if (self.cached_input_tokens or 0) + (self.cache_write_tokens or 0) > self.input_tokens:
            raise ValueError("Cached tokens exceed input")
        if (self.reasoning_tokens or 0) > self.output_tokens:
            raise ValueError("Reasoning exceeds output")
        return self


class ModelConfig(Contract):
    provider: Identifier
    model: Identifier
    max_input_tokens: TokenLimit
    max_output_tokens: TokenLimit
    timeout_seconds: float = Field(default=15, gt=0, le=120)
    attempts: int = Field(default=1, ge=1, le=3)


class Task(Contract):
    agent: Agent
    data: dict[str, JsonValue] = Field(repr=False)
    schema_version: Identifier
    locale: Literal["fr-CA", "en-CA"] = "fr-CA"
    job_id: int | None = Field(default=None, gt=0)
    job_hash: str | None = None
    candidate_fingerprint: str | None = None
    fact_ids: tuple[str, ...] = ()
    profile_version: str | None = None
    cacheable: bool = False

    @model_validator(mode="after")
    def context(self):
        if self.job_id and not self.job_hash:
            raise ValueError("Job content hash required")
        return self


class Request(Contract):
    request_id: UUID = Field(default_factory=uuid4)
    agent: Agent
    config: ModelConfig
    instructions: str = Field(repr=False)
    task_input: str = Field(repr=False)
    output_schema: dict = Field(repr=False)
    prompt_hash: str


class Reply(Contract):
    """Wire envelope. Payload and usage require independent validation."""
    provider: Identifier
    model: Identifier
    refused: bool = False
    output: JsonValue = Field(default=None, repr=False)
    usage: JsonValue = Field(default=None, repr=False)
    provider_request_id: Identifier | None = None
    warnings: tuple[Literal["truncated", "incomplete", "filtered"], ...] = ()


class Result(Contract):
    run_id: UUID
    status: Status
    attempts: int
    provider: Identifier | None = None
    model: Identifier | None = None
    provider_request_id: Identifier | None = None
    output: SerializeAsAny[BaseModel] | None = Field(default=None, repr=False)
    usage: Usage | None = None
    accounted_cad: Decimal | None = None
    duration_ms: int = 0
    warnings: tuple[str, ...] = ()
    cache_hit: bool = False
    reconciliation_required: bool = False
