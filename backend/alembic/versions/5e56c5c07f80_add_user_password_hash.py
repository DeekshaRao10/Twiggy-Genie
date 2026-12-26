"""add user password hash

Revision ID: 5e56c5c07f80
Revises: 4759e1bfd080
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "5e56c5c07f80"
down_revision: Union[str, Sequence[str], None] = "4759e1bfd080"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("password_hash", sa.String(length=255), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("users", "password_hash")