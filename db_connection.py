"""Connect to the Neon PostgreSQL database."""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import quote

import psycopg

ROOT = Path(__file__).resolve().parent
ENV_PATH = ROOT / ".env"

DB_USER = "neondb_owner"
DB_HOST = "ep-raspy-wildflower-bl7z57yy-pooler.c-17.us-east-1.aws.neon.tech"
DB_NAME = "neondb"
DB_QUERY = "sslmode=require&channel_binding=require"


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def load_env_file(path: Path = ENV_PATH) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values

    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = _unquote(value)
    return values


def get_db_password() -> str:
    password = os.environ.get("DB_PASSWORD")
    if not password:
        password = load_env_file().get("DB_PASSWORD")
    if not password:
        raise RuntimeError("DB_PASSWORD is missing. Set it in the .env file.")
    return password


def get_dsn() -> str:
    password = quote(get_db_password(), safe="")
    return (
        f"postgresql://{DB_USER}:{password}@{DB_HOST}/{DB_NAME}?{DB_QUERY}"
    )


def connect() -> psycopg.Connection:
    """Open a connection to the Neon database."""
    return psycopg.connect(get_dsn())
