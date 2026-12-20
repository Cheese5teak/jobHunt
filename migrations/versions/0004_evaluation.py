"""Add nullable evaluation provenance. Existing rows have no simulation identity."""

from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
COLUMNS = ("identity_key", "fact_hash", "preference_hash", "schema_version",
           "model_config", "run_id", "evaluated_at", "evaluation_status", "mode")


def upgrade():
    for name in COLUMNS:
        op.add_column("evaluations", sa.Column(name, sa.Text))
    op.add_column("evaluations", sa.Column("score", sa.Numeric(5, 2)))
    op.create_index("uq_evaluations_identity", "evaluations", ["identity_key"], unique=True)


def downgrade():
    op.drop_index("uq_evaluations_identity", table_name="evaluations")
    for name in ("score", *reversed(COLUMNS)):
        op.drop_column("evaluations", name)
