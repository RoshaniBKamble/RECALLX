"""PostgreSQL access for RECALLX (SQLAlchemy 2.0 async + asyncpg).

DATABASE_URL is a standard libpq URL (postgresql://user:pass@host/db?sslmode=require).
It is translated to an asyncpg URL for the app and a psycopg URL for Alembic migrations.
"""
import os
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from dotenv import load_dotenv
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def _parts():
    raw = os.environ["DATABASE_URL"]
    p = urlparse(raw)
    return p, dict(parse_qsl(p.query))


def async_url_and_args() -> tuple[str, dict]:
    p, q = _parts()
    sslmode = q.pop("sslmode", None)
    q.pop("channel_binding", None)
    url = urlunparse(p._replace(scheme="postgresql+asyncpg", query=urlencode(q)))
    # statement_cache_size=0 keeps asyncpg compatible with pooled (pgbouncer) endpoints.
    args: dict = {"statement_cache_size": 0}
    if sslmode and sslmode != "disable":
        args["ssl"] = "require"
    return url, args


def sync_url() -> str:
    p, _ = _parts()
    return urlunparse(p._replace(scheme="postgresql+psycopg"))


class Base(DeclarativeBase):
    pass


_url, _args = async_url_and_args()
engine = create_async_engine(
    _url,
    connect_args=_args,
    # pool_pre_ping costs ~900 ms per checkout against a remote pooled endpoint; connections are
    # instead recycled before the pooler's idle timeout and kept warm by keep_warm().
    pool_pre_ping=False,
    pool_size=8,
    max_overflow=8,
    pool_recycle=180,
)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
# Read-only paths skip the explicit BEGIN round trip (~210 ms to the hosted database). Writes always
# use SessionLocal, which keeps full transactional semantics.
ReadSessionLocal = async_sessionmaker(engine.execution_options(isolation_level="AUTOCOMMIT"),
                                      expire_on_commit=False, class_=AsyncSession)


async def get_session():
    async with SessionLocal() as session:
        yield session


async def get_read_session():
    async with ReadSessionLocal() as session:
        yield session


async def keep_warm(interval: float = 120.0) -> None:
    """Ping the database periodically so the hosted compute does not suspend (cold starts take ~10 s)."""
    import asyncio
    import logging

    from sqlalchemy import text

    async def _one():
        async with engine.connect() as conn:
            await conn.execute(text("select 1"))

    try:  # pre-open a few pooled connections so the first dashboard load skips TLS handshakes
        await asyncio.gather(*[_one() for _ in range(4)])
    except Exception:  # noqa: BLE001
        pass
    while True:
        try:
            await _one()
        except Exception as exc:  # noqa: BLE001 - a failed ping must never kill the loop
            logging.getLogger("recallx.db").warning("keep-warm ping failed: %s", type(exc).__name__)
            await engine.dispose()  # drop possibly dead pooled connections
        await asyncio.sleep(interval)


def run_migrations() -> None:
    """Apply Alembic migrations to head (idempotent)."""
    from alembic import command
    from alembic.config import Config

    root = Path(__file__).resolve().parent.parent
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "migrations"))
    command.upgrade(cfg, "head")
