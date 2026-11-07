"""Add one-time verification tokens to the existing PhishDetect schema.

This starts the versioned migration chain; existing users, roles, timestamps,
sessions, and scan records are intentionally not altered or backfilled.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261103_01"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("email_verification_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_email_verification_user_id", "email_verification_tokens", ["user_id"])


def downgrade():
    # Only empty-table rollback is automatic. Never destroy issued credentials.
    if context_offline():
        raise RuntimeError("Downgrade requires an online empty-table check")
    if op.get_bind().execute(sa.text("SELECT EXISTS (SELECT 1 FROM email_verification_tokens)")).scalar():
        raise RuntimeError("Token records exist; archive/rollback requires explicit operator review")
    op.drop_index("ix_email_verification_user_id", table_name="email_verification_tokens")
    op.drop_table("email_verification_tokens")


def context_offline():
    from alembic import context
    return context.is_offline_mode()
