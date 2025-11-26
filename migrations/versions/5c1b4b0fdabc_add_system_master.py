"""add system master

Revision ID: 5c1b4b0fdabc
Revises: 2e14f0be1913
Create Date: 2025-11-19 09:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "5c1b4b0fdabc"
down_revision = "2e14f0be1913"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "systems",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.Unicode(length=120), nullable=False),
        sa.Column("description", sa.UnicodeText(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_systems_name"), "systems", ["name"], unique=True)

    with op.batch_alter_table("projects", schema=None) as batch_op:
        batch_op.add_column(sa.Column("system_id", sa.Integer(), nullable=True))
        batch_op.create_index(batch_op.f("ix_projects_system_id"), ["system_id"])
        batch_op.create_foreign_key(
            "fk_projects_system_id", "systems", ["system_id"], ["id"], ondelete="SET NULL"
        )


def downgrade():
    with op.batch_alter_table("projects", schema=None) as batch_op:
        batch_op.drop_constraint("fk_projects_system_id", type_="foreignkey")
        batch_op.drop_index(batch_op.f("ix_projects_system_id"))
        batch_op.drop_column("system_id")

    op.drop_index(op.f("ix_systems_name"), table_name="systems")
    op.drop_table("systems")
