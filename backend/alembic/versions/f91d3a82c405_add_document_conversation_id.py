"""Add conversation_id to documents so each chat owns its own isolated files."""

from alembic import op
import sqlalchemy as sa

revision = "f91d3a82c405"
down_revision = "e8b41c73a502"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("conversation_id", sa.Integer(), nullable=True))
    op.create_index("ix_documents_conversation_id", "documents", ["conversation_id"])


def downgrade() -> None:
    op.drop_index("ix_documents_conversation_id", table_name="documents")
    op.drop_column("documents", "conversation_id")
