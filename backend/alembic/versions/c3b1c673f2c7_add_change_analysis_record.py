"""add_change_analysis_record

Revision ID: c3b1c673f2c7
Revises: 
Create Date: 2026-11-30 16:06:37.750739

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3b1c673f2c7'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema: Create change_analysis_records table."""
    op.create_table(
        "change_analysis_records",
        sa.Column("id", sa.Integer(), primary_key=True, index=True),
        sa.Column("repository_id", sa.Integer(), sa.ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("source_type", sa.String(length=50), nullable=False, server_default="latest_commit", index=True),
        sa.Column("base_commit", sa.String(length=120), nullable=True, server_default=""),
        sa.Column("target_commit", sa.String(length=120), nullable=True, server_default=""),
        sa.Column("base_ref", sa.String(length=120), nullable=True, server_default=""),
        sa.Column("head_ref", sa.String(length=120), nullable=True, server_default=""),
        sa.Column("pr_number", sa.Integer(), nullable=True),
        sa.Column("analysis_timestamp", sa.DateTime(timezone=True), nullable=True),
        sa.Column("changed_files", sa.JSON(), nullable=True),
        sa.Column("symbol_changes", sa.JSON(), nullable=True),
        sa.Column("impact_graph", sa.JSON(), nullable=True),
        sa.Column("risk_assessment", sa.JSON(), nullable=True),
        sa.Column("differential_bugs", sa.JSON(), nullable=True),
        sa.Column("regression_tests", sa.JSON(), nullable=True),
        sa.Column("documentation_drift", sa.JSON(), nullable=True),
        sa.Column("generated_report", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    """Downgrade schema: Drop change_analysis_records table."""
    op.drop_table("change_analysis_records")
