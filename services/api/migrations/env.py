import asyncio
import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

# Alembic is documented to run from the repository root, while the API
# package lives under services/api. Ensure that entry point can import `app`.
API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.core.config import settings
from app.database.base import Base

# Import all models so they are registered with Base.metadata.
from app.models import (
    Role,
    User,
    FarmerProfile,
    LandRecord,
    LandDocument,
    CropRecord,
    CropSeason,
    InsuranceClaim,
    ClaimDocument,
    ClaimStatusHistory,
    AuditLog,
    Commodity,
    MandiMarket,
    MarketPrice,
    ClaimDraft,
)

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

def run_migrations_offline():
    url = make_url(settings.database_url)

    context.configure(
        url=url.render_as_string(hide_password=False),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()

def do_run_migrations(connection):
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()

async def run_async_migrations():
    url = make_url(settings.database_url)

    if url.drivername == "postgresql":
        url = url.set(drivername="postgresql+asyncpg")

    query = dict(url.query)
    query.pop("sslmode", None)
    query.pop("channel_binding", None)
    url = url.set(query=query)

    connectable = create_async_engine(
        url,
        poolclass=pool.NullPool,
        connect_args={"ssl": "require"},
    )

    try:
        async with connectable.connect() as connection:
            await connection.run_sync(do_run_migrations)
    finally:
        await connectable.dispose()

def run_migrations_online():
    asyncio.run(run_async_migrations())

if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
