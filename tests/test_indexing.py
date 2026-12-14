from pathlib import Path

import psycopg
import pytest

from codecivil_rag.indexing import build_chunks, refresh_chunks, split_text
from codecivil_rag.ingestion.load import load_articles
from codecivil_rag.ingestion.parse_legi import iter_articles

FIXTURES = Path(__file__).parent / "fixtures"
LONG_ARTICLE = "LEGIARTI000049715065"


def test_short_text_is_one_part() -> None:
    assert split_text("Premier alinéa.\nSecond alinéa.", max_words=10) == [
        "Premier alinéa.\nSecond alinéa."
    ]


def test_long_text_is_split_between_paragraphs() -> None:
    text = "un deux trois\nquatre cinq\nsix sept huit neuf"

    assert split_text(text, max_words=5) == ["un deux trois\nquatre cinq", "six sept huit neuf"]


def test_a_paragraph_longer_than_the_limit_stays_whole() -> None:
    assert split_text("un deux trois quatre\ncinq", max_words=2) == [
        "un deux trois quatre",
        "cinq",
    ]


def test_every_chunk_carries_the_article_header() -> None:
    chunks = build_chunks("LEGIARTI1", "1240", "Livre III > Titre III", "a b\nc d", max_words=2)

    assert [chunk.id for chunk in chunks] == ["LEGIARTI1#0", "LEGIARTI1#1"]
    assert all(
        chunk.content.startswith("Code civil, article 1240. Livre III > Titre III.\n")
        for chunk in chunks
    )


def test_real_long_article_is_split() -> None:
    article = next(a for a in iter_articles(FIXTURES / "retrieval") if a.id == LONG_ARTICLE)

    chunks = build_chunks(article.id, article.num, article.breadcrumb, article.text)

    assert len(chunks) > 1
    assert all(len(chunk.content.split("\n", 1)[1].split()) <= 400 for chunk in chunks)


@pytest.mark.db
def test_only_in_force_versions_are_indexed_once(conn: psycopg.Connection) -> None:
    load_articles(conn, iter_articles(FIXTURES / "legi"))

    first = refresh_chunks(conn)
    second = refresh_chunks(conn)

    assert (first.indexed, first.chunks) == (2, 2)
    assert (second.indexed, second.chunks, second.removed) == (0, 0, 0)
    nums = [row[0] for row in conn.execute("SELECT num FROM chunk ORDER BY num")]
    assert nums == ["1240", "5"]


@pytest.mark.db
def test_repealed_articles_leave_the_index(conn: psycopg.Connection) -> None:
    load_articles(conn, iter_articles(FIXTURES / "legi"))
    refresh_chunks(conn)

    conn.execute("UPDATE article_version SET status = 'ABROGE' WHERE num = '5'")
    report = refresh_chunks(conn)

    assert report.removed == 1
    assert [row[0] for row in conn.execute("SELECT num FROM chunk")] == ["1240"]


@pytest.mark.db
def test_changed_articles_are_reindexed(conn: psycopg.Connection) -> None:
    load_articles(conn, iter_articles(FIXTURES / "legi"))
    refresh_chunks(conn)

    conn.execute(
        "UPDATE article_version SET text = 'Nouveau texte.', content_hash = 'changed'"
        " WHERE num = '1240'"
    )
    report = refresh_chunks(conn)

    assert (report.indexed, report.chunks) == (1, 1)
    row = conn.execute("SELECT content FROM chunk WHERE num = '1240'").fetchone()
    assert row is not None
    assert row[0].endswith("\nNouveau texte.")
