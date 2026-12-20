"""Preserve the original job row and attach identity aliases and source evidence."""

from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
EXTRA = ("updated_at", "salary_period", "work_arrangement", "working_hours", "modified_at")


def upgrade():
    for name in EXTRA:
        op.add_column("jobs", sa.Column(name, sa.Text))
    # Empty namespace is reserved for URL keys. All board namespaces are nonempty.
    op.create_table(
        "job_keys",
        sa.Column("namespace", sa.Text, primary_key=True),
        sa.Column("identifier", sa.Text, primary_key=True),
        sa.Column("job_id", sa.Integer, sa.ForeignKey("jobs.id"), nullable=False, index=True),
    )
    op.create_table(
        "job_observations",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("job_id", sa.Integer, sa.ForeignKey("jobs.id"), nullable=False, index=True),
        sa.Column("source", sa.Text, nullable=False),
        sa.Column("external_id", sa.Text),
        sa.Column("original_url", sa.Text, nullable=False),
        sa.Column("canonical_url", sa.Text, nullable=False),
        sa.Column("posted_at", sa.Text),
        sa.Column("updated_at", sa.Text),
        sa.Column("first_seen", sa.Text, nullable=False),
        sa.Column("last_seen", sa.Text, nullable=False),
        sa.Column("content_hash", sa.Text, nullable=False),
        sa.Column("raw_json", sa.Text, nullable=False),
        sa.Column("rules", sa.Text, nullable=False),
        sa.Column("snapshot_hash", sa.Text),
        sa.UniqueConstraint("job_id", "snapshot_hash", "rules"),
    )
    op.execute("INSERT INTO job_keys SELECT '', canonical_url, id FROM jobs")
    op.execute("""INSERT INTO job_keys SELECT source, external_id, id FROM jobs
                  WHERE external_id IS NOT NULL""")
    op.execute("""INSERT INTO job_observations
        (job_id, source, external_id, original_url, canonical_url, posted_at,
         first_seen, last_seen, content_hash, raw_json, rules)
        SELECT j.id, source, external_id, source_url, canonical_url, posted_at,
               discovered_at, last_seen_at, content_hash,
               json_object('company_name', c.name, 'title', title, 'description', description,
                           'location', location, 'language', locale, 'employment_type', employment_type,
                           'salary_min', salary_min, 'salary_max', salary_max, 'salary_currency', currency,
                           'original_url', source_url, 'source', source, 'external_id', external_id,
                           'posted_at', posted_at), 'legacy'
        FROM jobs j JOIN companies c ON c.id=j.company_id""")


def downgrade():
    op.drop_table("job_observations")
    op.drop_table("job_keys")
    for name in reversed(EXTRA):
        op.drop_column("jobs", name)
