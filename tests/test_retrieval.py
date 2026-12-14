from pathlib import Path

import psycopg
import pytest

from codecivil_rag.indexing import refresh_chunks
from codecivil_rag.ingestion.load import load_articles
from codecivil_rag.ingestion.parse_legi import iter_articles
from codecivil_rag.retrieval import article_numbers, search, search_fulltext

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Que dit l'article 1240 ?", ["1240"]),
        ("articles 515-11 et 1242", ["515-11"]),
        ("Art. 212 du Code civil", ["212"]),
        ("Que prévoit l'ARTICLE 371-1 ? Et l'article 371-1 ?", ["371-1"]),
        ("Combien de temps pour agir ?", []),
    ],
)
def test_article_numbers(question: str, expected: list[str]) -> None:
    assert article_numbers(question) == expected


@pytest.fixture
def indexed(conn: psycopg.Connection) -> psycopg.Connection:
    articles = [*iter_articles(FIXTURES / "legi"), *iter_articles(FIXTURES / "retrieval")]
    load_articles(conn, articles)
    refresh_chunks(conn)
    return conn


@pytest.mark.db
def test_fulltext_ors_the_words_of_a_question(indexed: psycopg.Connection) -> None:
    hits = search_fulltext(indexed, "Les époux se doivent-ils fidélité ?")

    assert hits[0].num == "212"


@pytest.mark.db
def test_fulltext_ignores_accents(indexed: psycopg.Connection) -> None:
    hits = search_fulltext(indexed, "fidelite entre epoux")

    assert hits[0].num == "212"


@pytest.mark.db
def test_fulltext_returns_one_hit_per_article(indexed: psycopg.Connection) -> None:
    hits = search_fulltext(indexed, "ordonnance de protection juge aux affaires familiales")

    assert len({hit.article_id for hit in hits}) == len(hits)


@pytest.mark.db
def test_fulltext_never_returns_repealed_versions(indexed: psycopg.Connection) -> None:
    hits = search_fulltext(indexed, "lieu d'ouverture de la succession")

    assert "110" not in {hit.num for hit in hits}


@pytest.mark.db
def test_stop_words_only_find_nothing(indexed: psycopg.Connection) -> None:
    assert search_fulltext(indexed, "de la et du") == []


@pytest.mark.db
def test_named_articles_come_first(indexed: psycopg.Connection) -> None:
    hits = search(indexed, "Que dit l'article 545 sur la fidélité des époux ?")

    assert [hit.num for hit in hits[:2]] == ["545", "212"]
