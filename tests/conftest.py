import os
from collections.abc import Iterator

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict

from codecivil_rag.db import migrate


@pytest.fixture
def conn() -> Iterator[psycopg.Connection]:
    url = os.environ.get("TEST_DATABASE_URL")
    if url is None:
        pytest.skip("TEST_DATABASE_URL is not set")
    # The fixture drops the whole schema: refuse anything that is not a test database.
    dbname = str(conninfo_to_dict(url).get("dbname", ""))
    if not dbname.endswith("_test"):
        pytest.fail(f"TEST_DATABASE_URL must point to a database ending in _test, got {dbname!r}")
    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute("DROP SCHEMA public CASCADE")
        connection.execute("CREATE SCHEMA public")
        migrate(connection)
        yield connection
