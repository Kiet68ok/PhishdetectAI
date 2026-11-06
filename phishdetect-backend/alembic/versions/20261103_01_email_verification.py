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
    # The User ORM model in this foundation already supports password-less
    # identities and records how an address was verified.  Make the existing
    # database schema match that model before application code can query it.
    op.alter_column("users", "password_hash", existing_type=sa.String(255), nullable=True)
    op.add_column("users", sa.Column("email_verified_via", sa.String(20), nullable=True))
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
    conn = op.get_bind()
    if conn.execute(sa.text("SELECT EXISTS (SELECT 1 FROM email_verification_tokens)")).scalar():
        raise RuntimeError("Token records exist; archive/rollback requires explicit operator review")
    if conn.execute(sa.text(
        "SELECT EXISTS (SELECT 1 FROM users "
        "WHERE password_hash IS NULL OR email_verified_via IS NOT NULL)"
    )).scalar():
        raise RuntimeError("User verification/password state exists; rollback requires explicit operator review")
    op.drop_index("ix_email_verification_user_id", table_name="email_verification_tokens")
    op.drop_table("email_verification_tokens")
    op.drop_column("users", "email_verified_via")
    op.alter_column("users", "password_hash", existing_type=sa.String(255), nullable=False)


def context_offline():
    from alembic import context
    return context.is_offline_mode()
