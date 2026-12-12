
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_roles
from app.database.postgres import get_db
from app.models.role import Role
from app.models.user import User
from app.models.audit_log import AuditLog
from app.schemas.auth import UserResponse

router = APIRouter(prefix="/admin", tags=["Administration"])


@router.get("/officers/pending", response_model=list[UserResponse])
async def get_pending_officers(
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(require_roles("admin")),
):
    role_result = await db.execute(
        select(Role).where(Role.name == "officer")
    )
    officer_role = role_result.scalar_one_or_none()

    if officer_role is None:
        raise HTTPException(
            status_code=500,
            detail="Officer role is not configured.",
        )

    result = await db.execute(
        select(User).where(
            User.role_id == officer_role.id,
            User.is_verified.is_(False),
            User.is_active.is_(True),
        )
    )
    return result.scalars().all()


@router.patch(
    "/officers/{officer_id}/approve",
    response_model=UserResponse,
)
async def approve_officer(
    officer_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(require_roles("admin")),
):
    role_result = await db.execute(
        select(Role).where(Role.name == "officer")
    )
    officer_role = role_result.scalar_one_or_none()

    if officer_role is None:
        raise HTTPException(
            status_code=500,
            detail="Officer role is not configured.",
        )

    result = await db.execute(
        select(User).where(
            User.id == officer_id,
            User.role_id == officer_role.id,
        )
    )
    officer = result.scalar_one_or_none()

    if officer is None:
        raise HTTPException(
            status_code=404,
            detail="Officer account not found.",
        )

    if not officer.is_active:
        raise HTTPException(
            status_code=409,
            detail="Inactive officer account cannot be approved.",
        )

    if officer.is_verified:
        raise HTTPException(
            status_code=409,
            detail="Officer account is already approved.",
        )

    try:
        officer.is_verified = True

        db.add(
            AuditLog(
                admin_id=current_admin.id,
                target_user_id=officer.id,
                action="OFFICER_APPROVED",
                details="Officer account approved by administrator.",
            )
        )

        await db.commit()
        await db.refresh(officer)

    except Exception:
        await db.rollback()
        raise

    return officer


@router.patch(
    "/officers/{officer_id}/reject",
    response_model=UserResponse,
)
async def reject_officer(
    officer_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(require_roles("admin")),
):
    role_result = await db.execute(
        select(Role).where(Role.name == "officer")
    )
    officer_role = role_result.scalar_one_or_none()

    if officer_role is None:
        raise HTTPException(
            status_code=500,
            detail="Officer role is not configured.",
        )

    result = await db.execute(
        select(User).where(
            User.id == officer_id,
            User.role_id == officer_role.id,
        )
    )
    officer = result.scalar_one_or_none()

    if officer is None:
        raise HTTPException(
            status_code=404,
            detail="Officer account not found.",
        )

    if not officer.is_active:
        raise HTTPException(
            status_code=409,
            detail="Officer account is already inactive.",
        )

    try:
        officer.is_active = False
        officer.is_verified = False

        db.add(
            AuditLog(
                admin_id=current_admin.id,
                target_user_id=officer.id,
                action="OFFICER_REJECTED",
                details="Officer account rejected by administrator.",
            )
        )

        await db.commit()
        await db.refresh(officer)

    except Exception:
        await db.rollback()
        raise

    return officer


@router.get("/audit-logs")
async def get_audit_logs(
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(require_roles("admin")),
):
    result = await db.execute(
        select(AuditLog)
        .order_by(AuditLog.created_at.desc())
        .limit(100)
    )

    logs = result.scalars().all()

    return [
        {
            "id": log.id,
            "admin_id": log.admin_id,
            "target_user_id": log.target_user_id,
            "action": log.action,
            "details": log.details,
            "created_at": log.created_at,
        }
        for log in logs
    ]
