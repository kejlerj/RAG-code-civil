from pathlib import Path

import pytest

from codecivil_rag.config import Settings


def test_settings_come_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/example")
    monkeypatch.setenv("DATA_DIR", "/srv/data")

    settings = Settings()

    assert settings.database_url == "postgresql://localhost/example"
    assert settings.articles_dir == Path("/srv/data/code_civil/articles")


def test_database_url_has_no_default(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DATABASE_URL", raising=False)

    assert Settings().database_url == ""
