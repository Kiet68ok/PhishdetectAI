"""Explicit Google identity migration; existing users/hashes/sessions are untouched."""
from alembic import context, op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261103_02"
down_revision = "20261103_01"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column("users", "password_hash", existing_type=sa.String(255), nullable=True)
    op.add_column("users", sa.Column("email_verified_via", sa.String(20), nullable=True))
    op.create_table("auth_identities",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("provider_subject", sa.String(255), nullable=False),
        sa.Column("provider_email_snapshot", sa.String(255)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("provider", "provider_subject", name="uq_identity_provider_subject"),
        sa.UniqueConstraint("user_id", "provider", name="uq_identity_user_provider"),
    )
    op.create_index("ix_auth_identities_user_id", "auth_identities", ["user_id"])


def downgrade():
    if context.is_offline_mode():
        raise RuntimeError("Google downgrade requires an online data-preservation check")
    conn = op.get_bind()
    # Serialize the guard and DDL against concurrent identity creation/verification.
    conn.execute(sa.text("LOCK TABLE users, auth_identities IN ACCESS EXCLUSIVE MODE"))
    if conn.execute(sa.text("SELECT EXISTS (SELECT 1 FROM auth_identities) OR EXISTS "
                           "(SELECT 1 FROM users WHERE password_hash IS NULL OR email_verified_via IS NOT NULL)")).scalar():
        raise RuntimeError("Google identity or verification data exists; destructive downgrade refused")
    op.drop_index("ix_auth_identities_user_id", table_name="auth_identities")
    op.drop_table("auth_identities")
    op.drop_column("users", "email_verified_via")
    op.alter_column("users", "password_hash", existing_type=sa.String(255), nullable=False)
