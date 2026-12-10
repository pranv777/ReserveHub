"""email verification, refresh tokens, rate limiting

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-29
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

UUID = pg.UUID(as_uuid=True)
GEN = sa.text("gen_random_uuid()")
TS = sa.DateTime(timezone=True)
NEW_TABLES = ("auth_tokens", "refresh_tokens", "rate_limit_events")


def upgrade() -> None:
    op.add_column("profiles", sa.Column("email_verified_at", TS))
    op.execute(
        "UPDATE profiles SET email_verified_at = now()"
    )  # existing users stay able to sign in

    op.create_table(
        "auth_tokens",
        sa.Column("id", UUID, primary_key=True, server_default=GEN),
        sa.Column(
            "user_id", UUID, sa.ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", TS, nullable=False),
        sa.Column("used_at", TS),
        sa.Column("created_at", TS, nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "kind IN ('verify_email','reset_password')", name="ck_auth_tokens_kind_valid"
        ),
    )
    op.create_index("ix_auth_tokens_user_kind", "auth_tokens", ["user_id", "kind"])

    op.create_table(
        "refresh_tokens",
        sa.Column("id", UUID, primary_key=True, server_default=GEN),
        sa.Column(
            "user_id", UUID, sa.ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("family_id", UUID, nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", TS, nullable=False),
        sa.Column("revoked_at", TS),
        sa.Column("created_at", TS, nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_refresh_tokens_user", "refresh_tokens", ["user_id"])
    op.create_index("ix_refresh_tokens_family", "refresh_tokens", ["family_id"])

    op.create_table(
        "rate_limit_events",
        sa.Column("id", UUID, primary_key=True, server_default=GEN),
        sa.Column("key", sa.String(200), nullable=False),
        sa.Column("created_at", TS, nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_rate_limit_key_created", "rate_limit_events", ["key", "created_at"])

    for table in NEW_TABLES:  # every public table must have RLS (see migration 0002 and its test)
        op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    for table in NEW_TABLES:
        op.drop_table(table)
    op.drop_column("profiles", "email_verified_at")
