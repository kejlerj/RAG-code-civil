import psycopg
import pytest

from codecivil_rag.db import migrate

pytestmark = pytest.mark.db


def test_migrations_are_applied_once(conn: psycopg.Connection) -> None:
    applied = [row[0] for row in conn.execute("SELECT name FROM schema_migration ORDER BY name")]

    assert applied == ["001_init.sql", "002_chunk.sql"]
    assert migrate(conn) == []


def test_ingestion_run_status_is_constrained(conn: psycopg.Connection) -> None:
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute("INSERT INTO ingestion_run (source, status) VALUES ('test', 'unknown')")
