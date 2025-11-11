"""add system owner master

Revision ID: b5e545d3d68c
Revises: 3ce4b0d2cd0e
Create Date: 2025-10-30 19:05:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "b5e545d3d68c"
down_revision = "3ce4b0d2cd0e"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "system_owners",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("entra_id", sa.Unicode(length=120), nullable=False),
        sa.Column("name", sa.Unicode(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    with op.batch_alter_table("system_owners", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_system_owners_entra_id"),
            ["entra_id"],
            unique=True,
        )

    with op.batch_alter_table("projects", schema=None) as batch_op:
        batch_op.add_column(sa.Column("system_owner_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            "fk_projects_system_owner_id",
            "system_owners",
            ["system_owner_id"],
            ["id"],
        )
        batch_op.create_index(
            batch_op.f("ix_projects_system_owner_id"),
            ["system_owner_id"],
        )


def downgrade():
    with op.batch_alter_table("projects", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_projects_system_owner_id"))
        batch_op.drop_constraint("fk_projects_system_owner_id", type_="foreignkey")
        batch_op.drop_column("system_owner_id")

    with op.batch_alter_table("system_owners", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_system_owners_entra_id"))

    op.drop_table("system_owners")

