from datetime import UTC, datetime
from typing import Literal, get_args
from uuid import uuid4

from pydantic import BaseModel, Field


def now():
    return datetime.now(UTC)


Outcome = Literal["created", "updated", "unchanged", "invalid", "identity_conflict",
                  "revision_conflict", "database_error"]


class Result(BaseModel):
    index: int
    outcome: Outcome
    job_id: int | None = None
    category: str | None = None
    fields: list[str] = []
    potential_duplicate: bool = False


class Report(BaseModel):
    run_id: str = Field(default_factory=lambda: str(uuid4()))
    started_at: datetime = Field(default_factory=now)
    completed_at: datetime | None = None
    dry_run: bool = False
    records: list[Result] = []
    failures: list[str] = []
    warnings: list[str] = []

    def finish(self):
        self.completed_at = now()
        return self

    def summary(self):
        counts = dict.fromkeys(get_args(Outcome), 0)
        for item in self.records:
            counts[item.outcome] += 1
        return dict(self.model_dump(mode="json", exclude_none=True), received=len(self.records),
                    potential_duplicates=sum(r.potential_duplicate for r in self.records), **counts)

    def exit_code(self):
        if self.failures and not self.records:
            return 2
        return int(bool(self.failures) or any(r.outcome not in {"created", "updated", "unchanged"}
                                              for r in self.records))
