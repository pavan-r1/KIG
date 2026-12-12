"""add persistent farmer claim drafts

Revision ID: c47c200e739a
Revises: 78a751ac30bb
Create Date: 2026-12-12
"""

from alembic import op
import sqlalchemy as sa

revision = "c47c200e739a"
down_revision = "78a751ac30bb"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("claim_documents", sa.Column("upload_latitude", sa.Float(), nullable=True))
    op.add_column("claim_documents", sa.Column("upload_longitude", sa.Float(), nullable=True))
    op.add_column("claim_documents", sa.Column("upload_gps_accuracy_meters", sa.Float(), nullable=True))
    op.add_column("claim_documents", sa.Column("upload_location_captured_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("claim_documents", sa.Column("upload_location_source", sa.String(length=30), nullable=True))
    op.add_column("claim_documents", sa.Column("upload_location_consent", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.alter_column("claim_documents", "upload_location_consent", server_default=None)
    op.create_table(
        "claim_drafts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("farmer_id", sa.Integer(), sa.ForeignKey("farmer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("draft_data", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("farmer_id", name="uq_claim_drafts_farmer"),
    )
    op.create_index("ix_claim_drafts_farmer_id", "claim_drafts", ["farmer_id"])


def downgrade() -> None:
    op.drop_index("ix_claim_drafts_farmer_id", table_name="claim_drafts")
    op.drop_table("claim_drafts")
    op.drop_column("claim_documents", "upload_location_consent")
    op.drop_column("claim_documents", "upload_location_source")
    op.drop_column("claim_documents", "upload_location_captured_at")
    op.drop_column("claim_documents", "upload_gps_accuracy_meters")
    op.drop_column("claim_documents", "upload_longitude")
    op.drop_column("claim_documents", "upload_latitude")
