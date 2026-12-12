from importlib import resources

import psycopg


def migrate(conn: psycopg.Connection) -> list[str]:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migration ("
        " name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
    )
    done = {row[0] for row in conn.execute("SELECT name FROM schema_migration")}
    files = resources.files("codecivil_rag.migrations").iterdir()
    applied: list[str] = []
    for file in sorted((f for f in files if f.name.endswith(".sql")), key=lambda f: f.name):
        if file.name in done:
            continue
        with conn.transaction():
            conn.execute(file.read_text(encoding="utf-8"))
            conn.execute("INSERT INTO schema_migration (name) VALUES (%s)", (file.name,))
        applied.append(file.name)
    return applied
