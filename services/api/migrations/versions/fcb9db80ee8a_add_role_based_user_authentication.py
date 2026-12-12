
"""add role based user authentication

Revision ID: fcb9db80ee8a
Revises: 9e3b79970db9
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "fcb9db80ee8a"
down_revision: Union[str, Sequence[str], None] = "9e3b79970db9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Insert the three roles if they do not already exist.
    op.execute(
        """
        INSERT INTO roles (name, description)
        VALUES
            ('farmer', 'Farmer account'),
            ('officer', 'Agricultural officer account'),
            ('admin', 'System administrator account')
        ON CONFLICT (name) DO NOTHING
        """
    )

    # 2. Add role_id as nullable temporarily.
    op.add_column(
        "users",
        sa.Column("role_id", sa.Integer(), nullable=True),
    )

    # 3. Assign existing users the Farmer role.
    op.execute(
        """
        UPDATE users
        SET role_id = (
            SELECT id FROM roles WHERE name = 'farmer'
        )
        WHERE role_id IS NULL
        """
    )

    # 4. Make role_id mandatory.
    op.alter_column(
        "users",
        "role_id",
        existing_type=sa.Integer(),
        nullable=False,
    )

    # 5. Add the foreign-key constraint.
    op.create_foreign_key(
        "fk_users_role_id_roles",
        "users",
        "roles",
        ["role_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    # 6. Add an index.
    op.create_index(
        "ix_users_role_id",
        "users",
        ["role_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_users_role_id", table_name="users")

    op.drop_constraint(
        "fk_users_role_id_roles",
        "users",
        type_="foreignkey",
    )

    op.drop_column("users", "role_id")

    # Deliberately retain role records because other data
    # or application components may depend on them.
