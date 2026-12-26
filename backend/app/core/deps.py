"""FastAPI authentication and RBAC dependencies."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import decode_token
from app.models.user import User

DEMO_USER_EMAIL = "demo@risklens.local"
DEMO_USER_NAME = "Portfolio Visitor"


def build_ephemeral_demo_user(demo_sid: str | None = None) -> User:
    """Construct a stateless in-memory User principal for isolated guest demo sessions."""
    user = User(
        id=0,
        email=DEMO_USER_EMAIL,
        full_name=DEMO_USER_NAME,
        password_hash="",
        role="demo",
        workspace_id="public_preview",
        is_active=True,
        created_at=datetime.now(UTC),
    )
    user._demo_sid = demo_sid or "guest"  # type: ignore[attr-defined]
    return user


def get_demo_sid(user: User) -> str:
    return str(getattr(user, "_demo_sid", "guest"))


def is_demo_user(user: User) -> bool:
    return user.role == "demo"


def workspace_scope_filter(model_cls, user: User):
    """Enforce strict workspace & public-preview isolation on ORM queries."""
    if is_demo_user(user):
        if hasattr(model_cls, "visibility"):
            return model_cls.visibility == "public_preview"
        return model_cls.workspace_id == "__public_preview__"
    return model_cls.workspace_id == user.workspace_id

bearer_scheme = HTTPBearer(auto_error=False)


def get_client_ip(request: Request) -> str:
    if get_settings().trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def get_user_from_access_token(token: str, db: Session) -> User:
    try:
        payload = decode_token(token, expected_type="access")
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if payload.get("role") == "demo" and user_id == 0:
        if not get_settings().demo_mode_enabled:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Demo mode is disabled",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return build_ephemeral_demo_user(payload.get("demo_sid"))

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is inactive or no longer exists",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return get_user_from_access_token(credentials.credentials, db)


def require_roles(*allowed_roles: str) -> Callable[..., User]:
    allowed = set(allowed_roles)

    def _checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required role: {', '.join(sorted(allowed))}",
            )
        return user

    return _checker
