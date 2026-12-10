"""password authentication columns

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-28
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("profiles", sa.Column("password_hash", sa.String(255)))
    op.execute("CREATE UNIQUE INDEX uix_profiles_email_lower ON profiles (lower(email))")


def downgrade() -> None:
    op.execute("DROP INDEX uix_profiles_email_lower")
    op.drop_column("profiles", "password_hash")
