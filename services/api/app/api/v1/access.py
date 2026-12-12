
from fastapi import APIRouter, Depends

from app.core.dependencies import require_roles
from app.models.user import User

router = APIRouter(prefix="/access", tags=["Role-Based Access"])


@router.get("/farmer")
async def farmer_access(
    current_user: User = Depends(require_roles("farmer")),
):
    return {
        "message": "Farmer access granted",
        "user_id": current_user.id,
        "role": "farmer",
    }


@router.get("/officer")
async def officer_access(
    current_user: User = Depends(require_roles("officer")),
):
    return {
        "message": "Officer access granted",
        "user_id": current_user.id,
        "role": "officer",
    }


@router.get("/admin")
async def admin_access(
    current_user: User = Depends(require_roles("admin")),
):
    return {
        "message": "Admin access granted",
        "user_id": current_user.id,
        "role": "admin",
    }
