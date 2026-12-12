"""Retain the redacted plan viewer projection across ephemeral runtime instances."""
from alembic import op
import sqlalchemy as sa

revision = "0010_redacted_evidence"
down_revision = "0009_review_workspace"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("artifacts", sa.Column("redacted_content", sa.LargeBinary(), nullable=True))


def downgrade() -> None:
    op.drop_column("artifacts", "redacted_content")
