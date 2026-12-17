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
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=5,
    pool_recycle=300,
)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def get_session():
    async with SessionLocal() as session:
        yield session


def run_migrations() -> None:
    """Apply Alembic migrations to head (idempotent)."""
    from alembic import command
    from alembic.config import Config

    root = Path(__file__).resolve().parent.parent
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "migrations"))
    command.upgrade(cfg, "head")
