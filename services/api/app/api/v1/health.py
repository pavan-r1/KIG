
from fastapi import APIRouter, HTTPException

from app.database.postgres import check_database_connection

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("/live")
async def live():
    return {
        "status": "alive",
        "service": "KIG API",
    }


@router.get("/ready")
async def ready():
    connected = await check_database_connection()

    if not connected:
        raise HTTPException(
            status_code=503,
            detail="PostgreSQL database is not connected",
        )

    return {
        "status": "ready",
        "database": "PostgreSQL connected",
    }
