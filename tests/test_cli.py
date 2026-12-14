import os
from pathlib import Path

import psycopg
import pytest

from codecivil_rag import cli
from codecivil_rag.ingestion.load import LoadReport, finish_run, start_run


def _no_download(*args: object) -> Path:
    raise AssertionError("the dump must not be downloaded")


def test_ingest_needs_a_database_before_downloading(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(cli, "download_latest_dump", _no_download)

    with pytest.raises(SystemExit):
        cli.main(["ingest"])


@pytest.mark.db
def test_ingest_skips_after_a_recent_success(
    conn: psycopg.Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])
    monkeypatch.setattr(cli, "download_latest_dump", _no_download)
    finish_run(conn, start_run(conn, "dump-a"), LoadReport())

    assert cli.main(["ingest", "--skip-if-recent", "7"]) == 0


@pytest.mark.db
def test_load_indexes_then_search_finds_the_article(
    conn: psycopg.Connection,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])
    fixtures = Path(__file__).parent / "fixtures" / "legi"

    assert cli.main(["load", "--dir", str(fixtures)]) == 0
    assert "2 articles indexed into 2 chunks" in capsys.readouterr().out

    assert cli.main(["search", "réparer le dommage causé à autrui", "-k", "1"]) == 0
    assert capsys.readouterr().out.startswith("1. article 1240")
