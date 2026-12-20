from typing import Literal, Protocol

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from .schemas import Namespace, RawJobPosting


class SourceConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)
    source_name: Namespace
    host: str = Field(pattern=r"^[a-z0-9.-]+$")
    connect: float = Field(default=5, gt=0)
    read: float = Field(default=15, gt=0)
    attempts: int = Field(default=3, ge=1, le=10)
    pages: int = Field(default=20, ge=1)
    records: int = Field(default=500, ge=1)
    interval: float = Field(default=1, ge=1)
    retry_cap: float = Field(default=30, gt=0)
    deadline: float = Field(default=120, gt=0)
    max_bytes: int = Field(default=2_097_152, ge=1)


class Diagnostic(BaseModel):
    severity: Literal["warning", "error"]
    category: Literal["incomplete_metadata", "malformed_page", "source_unavailable", "truncated"]


class DiscoveryPage(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    postings: list[RawJobPosting]
    observed_at: AwareDatetime
    next_cursor: str | None = Field(default=None, min_length=1)
    diagnostics: list[Diagnostic] = []


class JobSourceAdapter(Protocol):
    config: SourceConfig

    def fetch_page(self, cursor: str | None) -> DiscoveryPage: ...


class SourceFailure(Exception):
    def __init__(self, category: str):
        self.category = category
        super().__init__(category)
