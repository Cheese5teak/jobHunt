"""Add the attempt ledger without changing discovery or application records."""

from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"


def upgrade():
    op.create_table(
        "agent_runs",
        sa.Column("run_id", sa.Text, primary_key=True),
        sa.Column("attempt", sa.Integer, primary_key=True),
        sa.Column("agent", sa.Text, nullable=False),
        sa.Column("provider", sa.Text),
        sa.Column("model", sa.Text),
        sa.Column("job_id", sa.Integer, sa.ForeignKey("jobs.id")),
        sa.Column("prompt_hash", sa.Text),
        sa.Column("fingerprint", sa.Text),
        sa.Column("schema_version", sa.Text, nullable=False),
        sa.Column("pricing_version", sa.Text),
        sa.Column("month_utc", sa.Text, nullable=False, index=True),
        sa.Column("started_at", sa.Text, nullable=False),
        sa.Column("completed_at", sa.Text),
        sa.Column("status", sa.Text, nullable=False),
        sa.Column("error_category", sa.Text),
        sa.Column("state", sa.Text, nullable=False),
        sa.Column("estimate_micro_cad", sa.Integer, nullable=False),
        sa.Column("accounted_micro_cad", sa.Integer),
        sa.Column("input_tokens", sa.Integer),
        sa.Column("cached_input_tokens", sa.Integer),
        sa.Column("cache_write_tokens", sa.Integer),
        sa.Column("output_tokens", sa.Integer),
        sa.CheckConstraint("attempt >= 0 AND estimate_micro_cad >= 0 AND accounted_micro_cad >= 0"),
        sa.CheckConstraint("state IN ('reserved','held','settled','blocked','cache_hit')"),
        sa.CheckConstraint("state != 'settled' OR accounted_micro_cad IS NOT NULL"),
        sa.CheckConstraint("state NOT IN ('reserved','held') OR estimate_micro_cad > 0"),
    )


def downgrade():
    op.drop_table("agent_runs")
