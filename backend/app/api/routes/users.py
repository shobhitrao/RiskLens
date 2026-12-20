"""Admin-only user management endpoints."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_client_ip, require_roles
from app.core.security import hash_password
from app.models.user import RefreshToken, User
from app.schemas.auth import UserCreateRequest, UserResponse, UserUpdateRequest
from app.services.audit_service import record_audit

router = APIRouter(prefix="/users", tags=["User Management"])


@router.get("", response_model=list[UserResponse], summary="List all users (Admin only)")
def list_users(
    _: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> list[UserResponse]:
    users = db.scalars(select(User).order_by(User.created_at.asc())).all()
    return [UserResponse.model_validate(u) for u in users]


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED, summary="Create a new Admin or Analyst user (Admin only)")
def create_user(
    payload: UserCreateRequest,
    request: Request,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> UserResponse:
    email = payload.email.lower().strip()
    if db.scalar(select(User).where(User.email == email)) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A user with this email already exists")

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=payload.role,
        is_active=payload.is_active,
    )
    db.add(user)
    db.flush()
    record_audit(
        db,
        action="user.created",
        resource_type="user",
        resource_id=str(user.id),
        actor=admin,
        ip_address=get_client_ip(request),
        details={"email": user.email, "role": user.role},
        commit=False,
    )
    db.commit()
    db.refresh(user)
    return UserResponse.model_validate(user)


@router.patch("/{user_id}", response_model=UserResponse, summary="Update user profile, role, active state, or password (Admin only)")
def update_user(
    user_id: int,
    payload: UserUpdateRequest,
    request: Request,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> UserResponse:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    if user.id == admin.id and payload.is_active is False:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot deactivate your own account")
    if user.id == admin.id and payload.role is not None and payload.role != "admin":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot demote your own admin role")

    changes: dict = {}
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
        changes["full_name"] = user.full_name
    if payload.role is not None and payload.role != user.role:
        changes["role"] = {"from": user.role, "to": payload.role}
        user.role = payload.role
    if payload.is_active is not None and payload.is_active != user.is_active:
        changes["is_active"] = {"from": user.is_active, "to": payload.is_active}
        user.is_active = payload.is_active
    if payload.password is not None:
        user.password_hash = hash_password(payload.password)
        changes["password_reset"] = True

    if payload.is_active is False or payload.password is not None:
        now = datetime.now(UTC)
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )

    record_audit(
        db,
        action="user.updated",
        resource_type="user",
        resource_id=str(user.id),
        actor=admin,
        ip_address=get_client_ip(request),
        details=changes,
        commit=False,
    )
    db.commit()
    db.refresh(user)
    return UserResponse.model_validate(user)
