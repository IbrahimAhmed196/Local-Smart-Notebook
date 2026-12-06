"""Create infographics table for persistent infographic storage."""

from alembic import op
import sqlalchemy as sa

revision = "e8b41c73a502"
down_revision = "d4f8a21c90e1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "infographics",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("notebook_id", sa.Integer(), sa.ForeignKey("notebooks.id"), nullable=False),
        sa.Column(
            "conversation_id",
            sa.Integer(),
            sa.ForeignKey("conversations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "document_id",
            sa.Integer(),
            sa.ForeignKey("documents.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("source_filename", sa.String(), nullable=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=True),
        sa.Column("plan", sa.JSON(), nullable=False),
        sa.Column("image_data", sa.LargeBinary(), nullable=False),
        sa.Column("mime_type", sa.String(), nullable=False, server_default="image/png"),
        sa.Column("file_path", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_infographics_id", "infographics", ["id"])
    op.create_index("ix_infographics_notebook_id", "infographics", ["notebook_id"])
    op.create_index("ix_infographics_conversation_id", "infographics", ["conversation_id"])


def downgrade() -> None:
    op.drop_index("ix_infographics_conversation_id", table_name="infographics")
    op.drop_index("ix_infographics_notebook_id", table_name="infographics")
    op.drop_index("ix_infographics_id", table_name="infographics")
    op.drop_table("infographics")
