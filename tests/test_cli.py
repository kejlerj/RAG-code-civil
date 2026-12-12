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
