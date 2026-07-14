from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import text
from app.config import settings

engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,
    connect_args={
        "check_same_thread": False,  # Required for aiosqlite
    },
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db():
    """FastAPI dependency: yields an async SQLAlchemy session.

    Commits on success, rolls back on exception.
    Services should NOT call session.commit() — the dependency handles the
    transaction boundary.
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def init_db() -> None:
    """Verify database connectivity and enable SQLite PRAGMAs.

    Does NOT create tables — the schema is already created by init_db.py
    in the project root. Only enables foreign keys and WAL mode at the
    connection level.
    """
    async with engine.begin() as conn:
        await conn.execute(text("PRAGMA foreign_keys = ON;"))
        await conn.execute(text("PRAGMA journal_mode = WAL;"))
