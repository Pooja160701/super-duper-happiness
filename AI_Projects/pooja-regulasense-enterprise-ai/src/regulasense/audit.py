from sqlalchemy.ext.asyncio import AsyncSession
from .models import AuditEvent
from .security import Principal


async def record(
    db: AsyncSession,
    principal: Principal,
    action: str,
    resource_type: str,
    resource_id: str,
    request_id: str,
    metadata: dict | None = None,
):
    db.add(
        AuditEvent(
            tenant_id=principal.tenant_id,
            actor_id=principal.user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            request_id=request_id,
            metadata_json=metadata or {},
        )
    )
