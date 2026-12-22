"""Store the resumable preparation result on its existing application."""
from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"


def upgrade():
    op.add_column("applications", sa.Column("preparation", sa.JSON))


def downgrade():
    op.drop_column("applications", "preparation")
