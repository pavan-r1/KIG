"""add land documents uploaded during farmer registration

Revision ID: f03429b21d67
Revises: d918a40f2c61
Create Date: 2026-12-12
"""
from alembic import op
import sqlalchemy as sa

revision = "f03429b21d67"
down_revision = "d918a40f2c61"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "land_documents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("land_id", sa.Integer(), sa.ForeignKey("land_records.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_type", sa.String(length=50), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("storage_key", sa.String(length=500), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=True),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_land_documents_land_id", "land_documents", ["land_id"])


def downgrade() -> None:
    op.drop_index("ix_land_documents_land_id", table_name="land_documents")
    op.drop_table("land_documents")
