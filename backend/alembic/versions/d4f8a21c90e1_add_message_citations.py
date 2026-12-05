"""Add citations JSON column to messages."""

from alembic import op
import sqlalchemy as sa

revision = "d4f8a21c90e1"
down_revision = "aa258e4a9907"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("messages", sa.Column("citations", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("messages", "citations")
