"""convert project columns to unicode

Revision ID: 2e14f0be1913
Revises: b5e545d3d68c
Create Date: 2025-10-31 08:36:58.173681

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '2e14f0be1913'
down_revision = 'b5e545d3d68c'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("projects") as batch:
        batch.alter_column(
            "fiscal_year",
            existing_type=sa.String(length=20),
            type_=sa.Unicode(length=20),
            existing_nullable=False,
        )
        batch.alter_column(
            "dev_type",
            existing_type=sa.String(length=20),
            type_=sa.Unicode(length=20),
            existing_nullable=False,
        )
        batch.alter_column(
            "name",
            existing_type=sa.String(length=255),
            type_=sa.Unicode(length=255),
            existing_nullable=False,
        )
        batch.alter_column(
            "description",
            existing_type=sa.Text(),
            type_=sa.UnicodeText(),
            existing_nullable=True,
        )
        batch.alter_column(
            "owner",
            existing_type=sa.String(length=120),
            type_=sa.Unicode(length=120),
            existing_nullable=True,
        )


def downgrade():
    with op.batch_alter_table("projects") as batch:
        batch.alter_column(
            "owner",
            existing_type=sa.Unicode(length=120),
            type_=sa.String(length=120),
            existing_nullable=True,
        )
        batch.alter_column(
            "description",
            existing_type=sa.UnicodeText(),
            type_=sa.Text(),
            existing_nullable=True,
        )
        batch.alter_column(
            "name",
            existing_type=sa.Unicode(length=255),
            type_=sa.String(length=255),
            existing_nullable=False,
        )
        batch.alter_column(
            "dev_type",
            existing_type=sa.Unicode(length=20),
            type_=sa.String(length=20),
            existing_nullable=False,
        )
        batch.alter_column(
            "fiscal_year",
            existing_type=sa.Unicode(length=20),
            type_=sa.String(length=20),
            existing_nullable=False,
        )
