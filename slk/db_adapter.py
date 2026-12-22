import os
import sqlite3

def connect_ledger_db(sqlite_path: str):
    """Uses PostgreSQL when DATABASE_URL is configured; defaults to local SQLite WAL."""
    db_url = os.environ.get("DATABASE_URL", "").strip()
    if db_url.startswith(("postgres://", "postgresql://")):
        import psycopg
        from psycopg.rows import dict_row
        normalized = db_url.replace("postgres://", "postgresql://", 1)
        return psycopg.connect(normalized, row_factory=dict_row, autocommit=False), "postgres"

    conn = sqlite3.connect(sqlite_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn, "sqlite"
