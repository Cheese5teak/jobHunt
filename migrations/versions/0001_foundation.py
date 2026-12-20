"""Local companies, jobs, evaluations and application history."""

from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None


def upgrade() -> None:
    op.create_table(
        "companies",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("canonical_domain", sa.Text(collation="NOCASE"), unique=True),
        sa.Column("career_url", sa.Text),
        sa.Column("source_config", sa.JSON),
    )
    op.create_table(
        "jobs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=False),
        sa.Column("source", sa.Text, nullable=False),
        sa.Column("external_id", sa.Text),
        sa.Column("source_url", sa.Text, nullable=False),
        sa.Column("canonical_url", sa.Text, nullable=False, unique=True),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("description", sa.Text, nullable=False),
        sa.Column("locale", sa.Text),
        sa.Column("location", sa.Text),
        sa.Column("salary_min", sa.Integer),
        sa.Column("salary_max", sa.Integer),
        sa.Column("currency", sa.String(3)),
        sa.Column("employment_type", sa.Text),
        sa.Column("posted_at", sa.DateTime),
        sa.Column("discovered_at", sa.DateTime, nullable=False),
        sa.Column("last_seen_at", sa.DateTime, nullable=False),
        sa.Column("content_hash", sa.Text, nullable=False),
        sa.Column("fingerprint", sa.Text, nullable=False, index=True),
        sa.UniqueConstraint("source", "external_id"),
        sa.CheckConstraint("salary_min >= 0 AND salary_max >= 0 AND salary_max >= salary_min"),
        sa.CheckConstraint("(salary_min IS NULL AND salary_max IS NULL) OR currency IS NOT NULL"),
        sa.CheckConstraint("last_seen_at >= discovered_at"),
        sa.CheckConstraint("locale IN ('fr-CA','en-CA','bilingual')"),
    )
    op.create_table(
        "evaluations",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("job_id", sa.Integer, sa.ForeignKey("jobs.id"), nullable=False),
        sa.Column("content_hash", sa.Text, nullable=False),
        sa.Column("candidate_hash", sa.Text, nullable=False),
        sa.Column("rubric_version", sa.Text, nullable=False),
        sa.Column("ratings", sa.JSON, nullable=False),
        sa.Column("evidence", sa.JSON, nullable=False),
        sa.Column("gaps", sa.JSON, nullable=False),
        sa.Column("decision", sa.Text, nullable=False),
        sa.Column("flags", sa.JSON, nullable=False),
        sa.Column("prompt_version", sa.Text, nullable=False),
        sa.Column("model_version", sa.Text, nullable=False),
        sa.UniqueConstraint("job_id", "content_hash", "candidate_hash", "rubric_version",
                            "prompt_version", "model_version"),
    )
    states = ("('discovered','evaluated','qualified','manual_review','archive','draft',"
              "'pending_review','approved','submitted','interview','rejected','closed',"
              "'offer','accepted','declined')")
    op.create_table(
        "applications",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("job_id", sa.Integer, sa.ForeignKey("jobs.id"), nullable=False, unique=True),
        sa.Column("document_ids", sa.JSON),
        sa.Column("state", sa.Text, nullable=False, server_default="discovered"),
        sa.Column("submitted_at", sa.DateTime),
        sa.Column("next_action", sa.Text),
        sa.Column("due_date", sa.Date),
        sa.Column("source", sa.Text),
        sa.Column("contact_reference", sa.Text),
        sa.Column("receipt", sa.Text),
        sa.CheckConstraint(f"state IN {states}"),
        sa.CheckConstraint("state != 'submitted' OR submitted_at IS NOT NULL"),
    )
    op.create_table(
        "application_events",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("application_id", sa.Integer, sa.ForeignKey("applications.id"), nullable=False),
        sa.Column("previous_state", sa.Text),
        sa.Column("new_state", sa.Text, nullable=False),
        sa.Column("timestamp", sa.DateTime, nullable=False, server_default=sa.func.now()),
        sa.Column("reason", sa.Text),
        sa.CheckConstraint(f"previous_state IN {states} AND new_state IN {states}"),
    )


def downgrade() -> None:
    for table in ("application_events", "applications", "evaluations", "jobs", "companies"):
        op.drop_table(table)
