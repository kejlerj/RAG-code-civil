from dataclasses import replace
from pathlib import Path

import psycopg
import pytest

from codecivil_rag.ingestion.load import (
    LoadReport,
    UnsafeDeletionError,
    fail_run,
    finish_run,
    last_success,
    load_articles,
    start_run,
)
from codecivil_rag.ingestion.models import Link
from codecivil_rag.ingestion.parse_legi import iter_articles

FIXTURES = Path(__file__).parent / "fixtures" / "legi"

pytestmark = pytest.mark.db


def test_first_load_then_reload_without_changes(conn: psycopg.Connection) -> None:
    articles = list(iter_articles(FIXTURES))

    first = load_articles(conn, articles)
    second = load_articles(conn, articles)

    assert (first.added, first.updated, first.unchanged) == (3, 0, 0)
    assert (second.added, second.updated, second.unchanged) == (0, 0, 3)
    row = conn.execute(
        "SELECT num, status, hierarchy->1->>'title' FROM article_version"
        " WHERE id = 'LEGIARTI000032041571'"
    ).fetchone()
    assert row == ("1240", "VIGUEUR", "Titre III : Des sources d'obligations")
    link_count = conn.execute(
        "SELECT count(*) FROM link WHERE source_id = 'LEGIARTI000032041571'"
    ).fetchone()
    assert link_count == (35,)


def test_changed_article_is_rewritten(conn: psycopg.Connection) -> None:
    articles = list(iter_articles(FIXTURES))
    load_articles(conn, articles)

    changed = [replace(articles[0], text="Nouveau texte."), *articles[1:]]
    report = load_articles(conn, changed)

    assert (report.updated, report.unchanged) == (1, 2)
    text = conn.execute(
        "SELECT text FROM article_version WHERE id = %s", (articles[0].id,)
    ).fetchone()
    assert text == ("Nouveau texte.",)


def test_full_load_deletes_missing_versions(conn: psycopg.Connection) -> None:
    articles = list(iter_articles(FIXTURES))
    load_articles(conn, articles)

    report = load_articles(conn, articles[:2], delete_missing=True, max_delete_ratio=0.5)

    assert report.deleted == 1
    assert conn.execute("SELECT count(*) FROM article_version").fetchone() == (2,)


def test_full_load_refuses_to_wipe_the_database(conn: psycopg.Connection) -> None:
    load_articles(conn, list(iter_articles(FIXTURES)))

    with pytest.raises(UnsafeDeletionError):
        load_articles(conn, [], delete_missing=True)

    assert conn.execute("SELECT count(*) FROM article_version").fetchone() == (3,)


def test_full_load_refuses_large_deletions(conn: psycopg.Connection) -> None:
    articles = list(iter_articles(FIXTURES))
    load_articles(conn, articles)

    with pytest.raises(UnsafeDeletionError):
        load_articles(conn, articles[:2], delete_missing=True)

    assert conn.execute("SELECT count(*) FROM article_version").fetchone() == (3,)


def test_changed_links_are_rewritten(conn: psycopg.Connection) -> None:
    articles = list(iter_articles(FIXTURES))
    load_articles(conn, articles)
    new_link = Link("LEGIARTI000000000009", "LEGITEXT000006070721", "9", "CITATION", "cible", "x")

    changed = [replace(articles[0], links=(new_link,)), *articles[1:]]
    report = load_articles(conn, changed)

    assert report.updated == 1
    rows = conn.execute(
        "SELECT target_id FROM link WHERE source_id = %s", (articles[0].id,)
    ).fetchall()
    assert rows == [("LEGIARTI000000000009",)]


def test_ingestion_runs_record_success_and_failure(conn: psycopg.Connection) -> None:
    ok = start_run(conn, "dump-a")
    finish_run(conn, ok, LoadReport(added=3))
    ko = start_run(conn, "dump-b")
    fail_run(conn, ko, "download failed")

    rows = conn.execute(
        "SELECT source, status, added, error, finished_at IS NOT NULL"
        " FROM ingestion_run ORDER BY id"
    ).fetchall()
    assert rows == [
        ("dump-a", "succeeded", 3, None, True),
        ("dump-b", "failed", None, "download failed", True),
    ]


def test_last_success_ignores_failed_runs(conn: psycopg.Connection) -> None:
    assert last_success(conn) is None
    fail_run(conn, start_run(conn, "dump-a"), "download failed")
    assert last_success(conn) is None

    ok = start_run(conn, "dump-b")
    finish_run(conn, ok, LoadReport())

    started = conn.execute("SELECT started_at FROM ingestion_run WHERE id = %s", (ok,)).fetchone()
    assert started is not None
    assert last_success(conn) == started[0]
