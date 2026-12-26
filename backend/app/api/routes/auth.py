"""JWT authentication endpoints (login, refresh rotation, logout, current user)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import (
    DEMO_USER_EMAIL,
    DEMO_USER_NAME,
    build_ephemeral_demo_user,
    get_client_ip,
    get_current_user,
)
from app.core.rate_limit import enforce_rate_limit
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.models.user import RefreshToken, User
from app.schemas.auth import (
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    TokenPairResponse,
    UserResponse,
)
from app.services.audit_service import record_audit

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _issue_pair(db: Session, user: User) -> TokenPairResponse:
    access_token, expires_in = create_access_token(
        user_id=user.id,
        email=user.email,
        role=user.role,
        full_name=user.full_name,
    )
    refresh_token, jti, refresh_exp = create_refresh_token(user.id)
    db.add(
        RefreshToken(
            user_id=user.id,
            jti=jti,
            token_hash=hash_token(refresh_token),
            expires_at=refresh_exp,
        )
    )
    return TokenPairResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=expires_in,
        user=UserResponse.model_validate(user),
    )


def _issue_demo_pair(demo_sid: str | None = None) -> TokenPairResponse:
    sid = demo_sid or uuid.uuid4().hex[:12]
    demo_user = build_ephemeral_demo_user(sid)
    access_token, expires_in = create_access_token(
        user_id=0,
        email=DEMO_USER_EMAIL,
        role="demo",
        full_name=DEMO_USER_NAME,
        extra_claims={"demo_sid": sid},
    )
    refresh_token, _jti, _refresh_exp = create_refresh_token(
        0,
        extra_claims={"role": "demo", "demo_sid": sid},
    )
    return TokenPairResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=expires_in,
        user=UserResponse.model_validate(demo_user),
    )


@router.post("/demo", response_model=TokenPairResponse, summary="Start an isolated one-click guest demo session")
def demo_login(request: Request, db: Session = Depends(get_db)) -> TokenPairResponse:
    settings = get_settings()
    if not settings.demo_mode_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo mode is currently disabled",
        )
    enforce_rate_limit(
        request,
        scope="auth_demo",
        max_requests=settings.demo_rate_limit_per_minute,
    )
    pair = _issue_demo_pair()
    record_audit(
        db,
        action="auth.demo_started",
        resource_type="user",
        resource_id="demo",
        actor_email=DEMO_USER_EMAIL,
        actor_role="demo",
        ip_address=get_client_ip(request),
        commit=True,
    )
    return pair


@router.post("/register", response_model=TokenPairResponse, status_code=status.HTTP_201_CREATED, summary="Create a new analyst account and issue JWT tokens")
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)) -> TokenPairResponse:
    email = payload.email.lower().strip()
    enforce_rate_limit(
        request,
        scope="auth_register",
        max_requests=10,
        subject=email,
    )
    if db.scalar(select(User).where(User.email == email)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role="analyst",
        workspace_id="pending",
        is_active=True,
        last_login_at=datetime.now(UTC),
    )
    db.add(user)
    db.flush()
    user.workspace_id = f"ws-{user.id}"
    pair = _issue_pair(db, user)
    record_audit(
        db,
        action="auth.register",
        resource_type="user",
        resource_id=str(user.id),
        actor=user,
        ip_address=get_client_ip(request),
        details={"role": user.role},
        commit=False,
    )
    db.commit()
    db.refresh(user)
    pair.user = UserResponse.model_validate(user)
    return pair


@router.post("/login", response_model=TokenPairResponse, summary="Authenticate and issue JWT access + refresh tokens")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> TokenPairResponse:
    email = payload.email.lower().strip()
    enforce_rate_limit(
        request,
        scope="auth_login",
        max_requests=get_settings().login_rate_limit_per_minute,
        subject=email,
    )
    user = db.scalar(select(User).where(User.email == email))
    ip = get_client_ip(request)

    if user is None or not verify_password(payload.password, user.password_hash):
        record_audit(
            db,
            action="auth.login_failed",
            resource_type="user",
            resource_id=email,
            actor_email=email,
            actor_role="anonymous",
            ip_address=ip,
            details={"reason": "invalid_credentials"},
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not user.is_active:
        record_audit(
            db,
            action="auth.login_blocked",
            resource_type="user",
            resource_id=str(user.id),
            actor=user,
            ip_address=ip,
            details={"reason": "account_disabled"},
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated. Contact an administrator.",
        )

    user.last_login_at = datetime.now(UTC)
    pair = _issue_pair(db, user)
    record_audit(
        db,
        action="auth.login",
        resource_type="user",
        resource_id=str(user.id),
        actor=user,
        ip_address=ip,
        details={"role": user.role},
        commit=False,
    )
    db.commit()
    return pair


@router.post("/refresh", response_model=TokenPairResponse, summary="Rotate refresh token and issue a fresh token pair")
def refresh(payload: RefreshRequest, request: Request, db: Session = Depends(get_db)) -> TokenPairResponse:
    enforce_rate_limit(
        request,
        scope="auth_refresh",
        max_requests=get_settings().refresh_rate_limit_per_minute,
    )
    try:
        decoded = decode_token(payload.refresh_token, expected_type="refresh")
        user_id = int(decoded["sub"])
        jti = str(decoded["jti"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        ) from exc

    if decoded.get("role") == "demo" and user_id == 0:
        if not get_settings().demo_mode_enabled:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Demo mode is disabled",
            )
        return _issue_demo_pair(decoded.get("demo_sid"))

    stored = db.scalar(select(RefreshToken).where(RefreshToken.jti == jti))
    if stored is None or stored.token_hash != hash_token(payload.refresh_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has been revoked or is invalid",
        )

    if stored.revoked_at is not None:
        # Refresh token replay detected: revoke all active sessions for this user
        now = datetime.now(UTC)
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == stored.user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        record_audit(
            db,
            action="auth.refresh_reuse_detected",
            resource_type="user",
            resource_id=str(stored.user_id),
            ip_address=get_client_ip(request),
            details={"jti": jti},
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has been revoked or is invalid",
        )

    now = datetime.now(UTC)
    exp = stored.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=UTC)
    if exp < now:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has expired",
        )

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is inactive",
        )

    stored.revoked_at = now
    pair = _issue_pair(db, user)
    db.commit()
    return pair


@router.post("/logout", summary="Revoke refresh token and log out")
def logout(
    payload: LogoutRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if current_user.role == "demo":
        return {"status": "logged_out"}

    if payload.refresh_token:
        try:
            decoded = decode_token(payload.refresh_token, expected_type="refresh")
            jti = str(decoded["jti"])
            stored = db.scalar(select(RefreshToken).where(RefreshToken.jti == jti, RefreshToken.user_id == current_user.id))
            if stored and stored.revoked_at is None:
                stored.revoked_at = datetime.now(UTC)
        except jwt.PyJWTError:
            pass

    record_audit(
        db,
        action="auth.logout",
        resource_type="user",
        resource_id=str(current_user.id),
        actor=current_user,
        ip_address=get_client_ip(request),
        commit=True,
    )
    return {"status": "logged_out"}


@router.get("/me", response_model=UserResponse, summary="Get authenticated user profile")
def me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(current_user)
