from pathlib import Path
from typing import Literal, TypeVar

from pydantic import Field, SecretStr, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

from app.schemas import Preferences, Profile

ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_file_encoding="utf-8",
                                      extra="ignore", hide_input_in_errors=True)

    app_env: str = Field(default="development", min_length=1)
    app_host: Literal["localhost", "127.0.0.1", "::1"] = "127.0.0.1"
    app_port: int = Field(default=8000, ge=1, le=65535)
    database_url: str = "sqlite:///./data/jobsearch.sqlite3"
    candidate_profile_path: Path = Path("candidate/profile.json")
    candidate_preferences_path: Path = Path("candidate/preferences.json")
    discovery_max_bytes: int = Field(default=5_242_880, gt=0, le=100_000_000)
    discovery_max_records: int = Field(default=500, gt=0, le=10_000)
    gmail_enabled: bool = False
    gmail_label_ids: str = ""
    gmail_query: str = Field(default="newer_than:30d", min_length=1, max_length=1024, repr=False)
    enable_paid_ai: bool = False
    enable_openai_smoke: bool = False
    openai_api_key: SecretStr | None = Field(default=None, exclude=True, repr=False)
    monthly_budget_cad: int = Field(default=50, ge=0)
    monthly_hard_limit_cad: int = Field(default=100, ge=0, le=100)

    @property
    def sqlite_url(self) -> URL:
        try:
            url = make_url(self.database_url)
        except ArgumentError:
            raise ValueError("Invalid database URL") from None
        path = url.database
        if (url.drivername != "sqlite" or url.host or url.username or url.password
                or url.port or url.query or not path or path == ":memory:"
                or path.startswith(("file:", "//", "\\\\"))):
            raise ValueError("Expected local SQLite file")
        return URL.create("sqlite", database=str((ROOT / path).resolve()))

    @model_validator(mode="after")
    def validate_settings(self):
        if self.enable_paid_ai or self.monthly_budget_cad > self.monthly_hard_limit_cad:
            raise ValueError("Invalid spending settings or paid execution disabled")
        self.sqlite_url
        return self


class CandidateConfigError(ValueError):
    """Safe to display without exposing private file contents."""


T = TypeVar("T", Profile, Preferences)


def read_private(path: Path, schema: type[T]) -> T:
    if path.drive.startswith("\\\\") or str(path).startswith("//"):
        raise CandidateConfigError("Expected local candidate files")
    try:
        return schema.model_validate_json((ROOT / path).read_bytes())
    except (OSError, ValidationError):
        raise CandidateConfigError(f"Missing or invalid {schema.__name__} file") from None


def load_candidate(settings: Settings) -> tuple[Profile, Preferences]:
    return (read_private(settings.candidate_profile_path, Profile),
            read_private(settings.candidate_preferences_path, Preferences))
