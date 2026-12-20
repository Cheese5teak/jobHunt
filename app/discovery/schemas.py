import re
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .identity import canonicalize

Required = Annotated[str, Field(pattern=r"\S")]
Namespace = Annotated[str, Field(pattern=r"^[\w.-]+(:[\w.-]+)*$", max_length=200)]
Salary = Annotated[int | float, Field(ge=0, le=9223372036854775807, allow_inf_nan=False)]


class RawJobPosting(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)
    company_name: Required
    title: Required
    description: Required
    description_format: Literal["text", "html"] = "text"
    original_url: str
    source: Namespace = "manual"
    external_id: Required | None = None
    posted_at: str | None = None
    updated_at: str | None = None
    location: Required | None = None
    employment_type: Required | None = None
    work_arrangement: Required | None = None
    salary_min: Salary | None = None
    salary_max: Salary | None = None
    salary_currency: str | None = Field(default=None, pattern="^[a-zA-Z]{3}$")
    salary_period: Required | None = None
    language: Required | None = None

    @field_validator("external_id")
    @classmethod
    def check_id(cls, value):
        if value and value.strip() != value:
            raise ValueError("Unexpected whitespace in external ID")
        return value

    @field_validator("original_url")
    @classmethod
    def check_url(cls, value):
        canonicalize(value)
        return value

    @field_validator("posted_at", "updated_at")
    @classmethod
    def check_date(cls, value):
        if value is not None:
            if not re.fullmatch(r"\d{4}-\d\d-\d\d(?:[T ]\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:Z|[+-]\d\d:\d\d)?)?", value):
                raise ValueError("Expected ISO date or datetime")
            (date if len(value) == 10 else datetime).fromisoformat(value)
        return value

    @field_validator("salary_max")
    @classmethod
    def salary_order(cls, value, info):
        if value is not None and value < (info.data.get("salary_min") or 0):
            raise ValueError("Invalid bounds")
        return value
