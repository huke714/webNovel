import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.models import RefreshToken, User

security = HTTPBearer(auto_error=False)

DEV_USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
# Precomputed on import for local seeding only; auth no longer falls back to this user.
DEV_PASSWORD_HASH = bcrypt.hashpw(b"dev", bcrypt.gensalt(rounds=12)).decode("utf-8")

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "author": {"books:read", "books:write", "ai:use"},
    "trainer": {"books:read", "books:write", "ai:use", "training:manage"},
    "admin": {"books:read", "books:write", "ai:use", "training:manage", "users:manage"},
}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


def normalize_email(email: str) -> str:
    return email.strip().lower()


def user_permissions(role: str) -> list[str]:
    return sorted(ROLE_PERMISSIONS.get(role, set()))


def create_access_token(user: User) -> tuple[str, int]:
    settings = get_settings()
    expires_delta = timedelta(minutes=settings.jwt_access_expire_minutes)
    now = utc_now()
    expire = now + expires_delta
    payload = {
        "sub": str(user.id),
        "role": user.role,
        "type": "access",
        "jti": str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "exp": expire,
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, int(expires_delta.total_seconds())


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_refresh_token() -> str:
    return secrets.token_urlsafe(64)


async def create_refresh_token(
    db: AsyncSession,
    user: User,
    request: Request,
    rotated_from: RefreshToken | None = None,
) -> str:
    settings = get_settings()
    raw_token = generate_refresh_token()
    refresh_token = RefreshToken(
        user_id=user.id,
        token_hash=hash_refresh_token(raw_token),
        token_id=uuid.uuid4(),
        expires_at=utc_now() + timedelta(days=settings.jwt_refresh_expire_days),
        rotated_from_id=rotated_from.id if rotated_from else None,
        user_agent=request.headers.get("user-agent", "")[:2000],
        ip_address=request.client.host if request.client else "",
    )
    db.add(refresh_token)
    await db.flush()
    return raw_token


async def revoke_refresh_token(db: AsyncSession, raw_token: str | None) -> None:
    if not raw_token:
        return
    result = await db.execute(select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(raw_token)))
    token = result.scalar_one_or_none()
    if token and token.revoked_at is None:
        token.revoked_at = utc_now()
        await db.flush()


async def rotate_refresh_token(db: AsyncSession, raw_token: str, request: Request) -> tuple[User, str]:
    result = await db.execute(select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(raw_token)))
    stored = result.scalar_one_or_none()
    if not stored:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    now = utc_now()
    if stored.revoked_at is not None:
        await db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == stored.user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token has been revoked")

    if stored.expires_at <= now:
        stored.revoked_at = now
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token has expired")

    user_result = await db.execute(select(User).where(User.id == stored.user_id))
    user = user_result.scalar_one_or_none()
    if not user or not user.is_active:
        stored.revoked_at = now
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User is inactive")

    stored.revoked_at = now
    new_token = await create_refresh_token(db, user, request, rotated_from=stored)
    return user, new_token


def _auth_error(detail: str = "Not authenticated") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except JWTError as exc:
        raise _auth_error("Invalid token") from exc
    if payload.get("type") != "access":
        raise _auth_error("Invalid token type")
    return payload


async def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> User:
    if creds is None:
        raise _auth_error()
    payload = decode_access_token(creds.credentials)
    try:
        user_id = uuid.UUID(str(payload["sub"]))
    except (KeyError, ValueError) as exc:
        raise _auth_error("Invalid token subject") from exc

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise _auth_error("User not found")
    return user


def require_roles(*roles: str):
    async def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role")
        return user

    return dependency


def require_permissions(*permissions: str):
    async def dependency(user: User = Depends(get_current_user)) -> User:
        allowed = ROLE_PERMISSIONS.get(user.role, set())
        missing = [permission for permission in permissions if permission not in allowed]
        if missing:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
        return user

    return dependency


async def require_trainer(user: User = Depends(require_permissions("training:manage"))) -> User:
    return user
