"""Mailbox checkpoints and incomplete postings. Existing rows are untouched."""

from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"


def upgrade():
    op.create_table("alert_messages",
        sa.Column("account", sa.Text, primary_key=True),
        sa.Column("message_id", sa.Text, primary_key=True),
        sa.Column("processed_at", sa.Text, nullable=False))
    op.create_table("alert_leads",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("identity", sa.Text, unique=True, nullable=False),
        sa.Column("source", sa.Text, nullable=False),
        sa.Column("message_id", sa.Text, nullable=False),
        sa.Column("discovered_at", sa.Text, nullable=False),
        sa.Column("fields", sa.JSON, nullable=False),
        sa.Column("job_id", sa.Integer, sa.ForeignKey("jobs.id")))
    op.create_table("alert_sync",
        sa.Column("scope", sa.Text, primary_key=True),
        sa.Column("checkpoint", sa.Integer),
        sa.Column("updated", sa.Text, nullable=False),
        sa.Column("report", sa.JSON, nullable=False))


def downgrade():
    for table in ("alert_sync", "alert_leads", "alert_messages"):
        op.drop_table(table)
