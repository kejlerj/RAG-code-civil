from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

import psycopg
from psycopg.types.json import Jsonb

from codecivil_rag.ingestion.models import ArticleVersion

MAX_DELETE_RATIO = 0.05


class UnsafeDeletionError(RuntimeError):
    pass


@dataclass
class LoadReport:
    added: int = 0
    updated: int = 0
    unchanged: int = 0
    deleted: int = 0

    def __str__(self) -> str:
        return (
            f"{self.added} added, {self.updated} updated, "
            f"{self.unchanged} unchanged, {self.deleted} deleted"
        )


def load_articles(
    conn: psycopg.Connection,
    articles: Iterable[ArticleVersion],
    delete_missing: bool = False,
    max_delete_ratio: float = MAX_DELETE_RATIO,
) -> LoadReport:
    report = LoadReport()
    seen: list[str] = []
    with conn.transaction():
        rows = conn.execute("SELECT id, content_hash FROM article_version").fetchall()
        existing: dict[str, str] = {row[0]: row[1] for row in rows}
        for article in articles:
            seen.append(article.id)
            previous_hash = existing.get(article.id)
            if previous_hash == article.content_hash:
                report.unchanged += 1
                continue
            _write(conn, article)
            if previous_hash is None:
                report.added += 1
            else:
                report.updated += 1

        if delete_missing:
            missing = set(existing) - set(seen)
            if existing and len(missing) > max_delete_ratio * len(existing):
                raise UnsafeDeletionError(
                    f"full load would delete {len(missing)} of {len(existing)} article versions"
                    f" (limit {max_delete_ratio:.0%}): the source looks incomplete, nothing was"
                    " written"
                )
            if missing:
                conn.execute("DELETE FROM article_version WHERE id = ANY(%s)", (list(missing),))
            report.deleted = len(missing)
    return report


def start_run(conn: psycopg.Connection, source: str) -> int:
    row = conn.execute(
        "INSERT INTO ingestion_run (source) VALUES (%s) RETURNING id", (source,)
    ).fetchone()
    assert row is not None
    return int(row[0])


def finish_run(conn: psycopg.Connection, run_id: int, report: LoadReport) -> None:
    conn.execute(
        "UPDATE ingestion_run SET status = 'succeeded', finished_at = now(),"
        " added = %s, updated = %s, unchanged = %s, deleted = %s WHERE id = %s",
        (report.added, report.updated, report.unchanged, report.deleted, run_id),
    )


def fail_run(conn: psycopg.Connection, run_id: int, error: str) -> None:
    conn.execute(
        "UPDATE ingestion_run SET status = 'failed', finished_at = now(), error = %s WHERE id = %s",
        (error, run_id),
    )


def last_success(conn: psycopg.Connection) -> datetime | None:
    row = conn.execute(
        "SELECT max(started_at) FROM ingestion_run WHERE status = 'succeeded'"
    ).fetchone()
    return row[0] if row else None


def _write(conn: psycopg.Connection, article: ArticleVersion) -> None:
    hierarchy = Jsonb([{"id": s.id, "title": s.title} for s in article.hierarchy])
    conn.execute(
        """
        INSERT INTO article_version (
            id, num, status, start_date, end_date, text, hierarchy, breadcrumb,
            content_hash, updated_at
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, now())
        ON CONFLICT (id) DO UPDATE SET
            num = EXCLUDED.num,
            status = EXCLUDED.status,
            start_date = EXCLUDED.start_date,
            end_date = EXCLUDED.end_date,
            text = EXCLUDED.text,
            hierarchy = EXCLUDED.hierarchy,
            breadcrumb = EXCLUDED.breadcrumb,
            content_hash = EXCLUDED.content_hash,
            updated_at = now()
        """,
        (
            article.id,
            article.num,
            article.status,
            article.start_date,
            article.end_date,
            article.text,
            hierarchy,
            article.breadcrumb,
            article.content_hash,
        ),
    )
    conn.execute("DELETE FROM link WHERE source_id = %s", (article.id,))
    if article.links:
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO link (source_id, position, target_id, target_text_id,"
                " target_num, link_type, direction, label)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                [
                    (
                        article.id,
                        position,
                        link.target_id,
                        link.target_text_id,
                        link.target_num,
                        link.link_type,
                        link.direction,
                        link.label,
                    )
                    for position, link in enumerate(article.links)
                ],
            )
