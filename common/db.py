"""Shared database helpers (Team 3). Every team gets its engine from here."""
from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCHEMA_FILE = PROJECT_ROOT / "sql" / "schema.sql"


def _load_dotenv() -> None:
    """Minimal .env loader so local runs work without extra packages."""
    env_file = PROJECT_ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


def get_db_url() -> str:
    _load_dotenv()
    url = os.getenv("FEEDBACK_DB_URL") or os.getenv("DB_URL")  # DB_URL = Team 1's name
    if url:
        return url
    user = os.getenv("POSTGRES_USER", "p7_user")
    pwd = os.getenv("POSTGRES_PASSWORD", "change_me")
    host = os.getenv("POSTGRES_HOST", "localhost")
    port = os.getenv("POSTGRES_PORT", "5432")
    db = os.getenv("FEEDBACK_DB", "feedback_db")
    return f"postgresql+psycopg2://{user}:{pwd}@{host}:{port}/{db}"


def get_engine() -> Engine:
    return create_engine(get_db_url(), pool_pre_ping=True, future=True)


def apply_schema(engine: Engine | None = None) -> None:
    """Create all contract tables (idempotent)."""
    engine = engine or get_engine()
    sql = SCHEMA_FILE.read_text(encoding="utf-8")
    with engine.begin() as conn:
        conn.exec_driver_sql(sql)


def table_count(engine: Engine, table: str) -> int:
    with engine.connect() as conn:
        return int(conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one())
