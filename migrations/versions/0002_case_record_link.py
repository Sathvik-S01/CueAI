"""Optional validated ServiceNow case-record link."""

from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("cases", sa.Column("servicenow_url", sa.String(512), nullable=True))


def downgrade():
    op.drop_column("cases","servicenow_url")
