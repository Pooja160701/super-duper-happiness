import uuid
from dataclasses import dataclass
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import jwt
from jwt import PyJWKClient
from .config import settings
from .db import get_db
from .models import User, Membership, Tenant

bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Principal:
    user_id: uuid.UUID
    tenant_id: uuid.UUID
    role: str
    subject: str


async def current_principal(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: AsyncSession = Depends(get_db)
) -> Principal:
    if not creds:
        raise HTTPException(401, "Authentication required")
    token = creds.credentials
    try:
        if settings.dev_auth_enabled and token == settings.dev_auth_token:
            claims = {
                "sub": "local-pooja-admin",
                "email": "admin@pooja.local",
                "name": "Pooja Local Admin",
            }
        else:
            if not settings.oidc_jwks_url:
                raise ValueError("OIDC is not configured")
            key = (
                PyJWKClient(settings.oidc_jwks_url, cache_keys=True)
                .get_signing_key_from_jwt(token)
                .key
            )
            claims = jwt.decode(
                token,
                key,
                algorithms=["RS256", "ES256"],
                audience=settings.oidc_audience,
                issuer=settings.oidc_issuer_url,
                options={"require": ["exp", "iat", "sub"]},
            )
        user = await db.scalar(
            select(User).where(User.oidc_subject == claims["sub"], User.status == "active")
        )
        if not user:
            raise HTTPException(403, "User is not provisioned")
        memberships = (
            (
                await db.execute(
                    select(Membership).where(
                        Membership.user_id == user.id, Membership.status == "active"
                    )
                )
            )
            .scalars()
            .all()
        )
        if len(memberships) != 1:
            raise HTTPException(403, "Exactly one active organization membership is required")
        membership = memberships[0]
        tenant = await db.scalar(
            select(Tenant).where(Tenant.id == membership.tenant_id, Tenant.status == "active")
        )
        if not tenant:
            raise HTTPException(403, "Organization is inactive")
        return Principal(user.id, membership.tenant_id, membership.role, claims["sub"])
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(401, "Invalid or expired access token")


def require_roles(*roles):
    async def guard(principal: Principal = Depends(current_principal)):
        if principal.role not in roles:
            raise HTTPException(403, "Insufficient permission")
        return principal

    return guard
