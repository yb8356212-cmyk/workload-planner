import os
import sqlite3
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = PROJECT_ROOT / "workload.db"
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def get_db_path(db_path=None):
    """Explicit path > WORKLOAD_DB_PATH env var > default demo database."""
    return str(db_path or os.environ.get("WORKLOAD_DB_PATH") or DEFAULT_DB_PATH)


def get_connection(db_path=None):
    conn = sqlite3.connect(get_db_path(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(db_path=None):
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    conn = get_connection(db_path)
    try:
        conn.executescript(schema)
        conn.commit()
    finally:
        conn.close()