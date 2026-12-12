
import logging

from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import settings

logger = logging.getLogger(__name__)

engine = None
SessionLocal = None


def initialize_database():
    global engine, SessionLocal

    if not settings.database_url:
        raise RuntimeError("DATABASE_URL is not configured.")

    url = make_url(settings.database_url)

    # Use the asyncpg driver.
    if url.drivername == "postgresql":
        url = url.set(drivername="postgresql+asyncpg")

    # Remove parameters unsupported by asyncpg.
    query = dict(url.query)
    query.pop("sslmode", None)
    query.pop("channel_binding", None)

    url = url.set(query=query)

    engine = create_async_engine(
        url,
        echo=False,
        pool_pre_ping=True,
        connect_args={"ssl": "require"},
    )

    SessionLocal = async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )


async def check_database_connection() -> bool:
    if engine is None:
        logger.error("PostgreSQL engine has not been initialized.")
        return False

    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

        return True

    except Exception:
        logger.exception("PostgreSQL connection check failed.")
        return False


async def get_db():
    if SessionLocal is None:
        raise RuntimeError("Database has not been initialized.")

    async with SessionLocal() as session:
        yield session


async def close_database():
    global engine, SessionLocal

    if engine is not None:
        await engine.dispose()

    engine = None
    SessionLocal = None
