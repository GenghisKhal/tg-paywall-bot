from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import settings
from app.models import Base

# Amvera's managed Postgres mandates SSL; asyncpg takes the mode via connect_args.
_connect_args = {"ssl": "require"} if settings.db_ssl else {}
engine = create_async_engine(
    settings.database_url, pool_pre_ping=True, connect_args=_connect_args
)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def init_db() -> None:
    """Create tables if they don't exist. Fine for v1; switch to Alembic when schema evolves."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
