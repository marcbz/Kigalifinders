"""Add listing_code and ai_writer_generations for the AI Writing Assistant.

Revision ID: 042
Revises: 041
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "042"
down_revision: Union[str, None] = "041"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "properties",
        sa.Column("listing_code", sa.String(length=4), nullable=True),
    )
    op.create_index("ix_properties_listing_code", "properties", ["listing_code"], unique=True)

    op.create_table(
        "ai_writer_generations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("property_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("properties.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("step", sa.String(length=40), nullable=False, server_default="generate"),
        sa.Column("style_tag", sa.String(length=60), nullable=True),
        sa.Column("inputs", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("outputs", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("offered_links", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("tokens_in", sa.Integer(), nullable=True),
        sa.Column("tokens_out", sa.Integer(), nullable=True),
        sa.Column("cost_usd", sa.Float(), nullable=True),
        sa.Column("model_name", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_ai_writer_generations_property_id", "ai_writer_generations", ["property_id"])
    op.create_index("ix_ai_writer_generations_created_by", "ai_writer_generations", ["created_by"])
    op.create_index("ix_ai_writer_generations_style_tag", "ai_writer_generations", ["style_tag"])
    op.create_index("ix_ai_writer_generations_created_at", "ai_writer_generations", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_ai_writer_generations_created_at", table_name="ai_writer_generations")
    op.drop_index("ix_ai_writer_generations_style_tag", table_name="ai_writer_generations")
    op.drop_index("ix_ai_writer_generations_created_by", table_name="ai_writer_generations")
    op.drop_index("ix_ai_writer_generations_property_id", table_name="ai_writer_generations")
    op.drop_table("ai_writer_generations")
    op.drop_index("ix_properties_listing_code", table_name="properties")
    op.drop_column("properties", "listing_code")
