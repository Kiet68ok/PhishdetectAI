from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditLog


async def write_audit_log(
    db: AsyncSession,
    *,
    actor_user_id: UUID | None,
    action: str,
    resource_type: str | None = None,
    resource_id: str | None = None,
    outcome: str = "success",
    client_ip: str | None = None,
    request_id: str | None = None,
    metadata: dict | None = None,
) -> None:
    """Never pass passwords, tokens, or raw request bodies via `metadata` —
    only non-sensitive, already-summarized context (SRS Integrity rules)."""
    db.add(
        AuditLog(
            actor_user_id=actor_user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            outcome=outcome,
            client_ip=client_ip,
            request_id=request_id,
            metadata_json=metadata,
        )
    )
