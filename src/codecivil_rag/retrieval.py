import re
from dataclasses import dataclass

import psycopg

_ARTICLE_REFERENCE = re.compile(r"\b(?:articles?|art\.)\s*(\d+(?:-\d+)*)", re.IGNORECASE)


@dataclass(frozen=True)
class Hit:
    article_id: str
    num: str
    chunk_id: str
    content: str
    score: float


def article_numbers(question: str) -> list[str]:
    return list(dict.fromkeys(_ARTICLE_REFERENCE.findall(question)))


def search_by_number(conn: psycopg.Connection, nums: list[str]) -> list[Hit]:
    if not nums:
        return []
    rows = conn.execute(
        """
        SELECT DISTINCT ON (article_id) article_id, num, id, content
        FROM chunk WHERE num = ANY(%s)
        ORDER BY article_id, position
        """,
        (nums,),
    ).fetchall()
    order = {num: index for index, num in enumerate(nums)}
    hits = [Hit(row[0], row[1], row[2], row[3], 1.0) for row in rows]
    return sorted(hits, key=lambda hit: order[hit.num])


def search_fulltext(conn: psycopg.Connection, question: str, limit: int = 30) -> list[Hit]:
    # Questions are written in plain language, so terms are OR-ed: requiring every
    # word of "mon voisin a abîmé ma voiture" would match nothing. Normalising the
    # rank by log length stops long articles from winning on sheer word count.
    rows = conn.execute(
        """
        WITH query AS (
            SELECT replace(
                plainto_tsquery('french_unaccent', %(question)s)::text, ' & ', ' | '
            )::tsquery AS q
        ),
        ranked AS (
            SELECT DISTINCT ON (c.article_id)
                c.article_id, c.num, c.id, c.content, ts_rank(c.tsv, query.q, 1) AS score
            FROM chunk c, query
            WHERE numnode(query.q) > 0 AND c.tsv @@ query.q
            ORDER BY c.article_id, score DESC
        )
        SELECT article_id, num, id, content, score FROM ranked
        ORDER BY score DESC, article_id
        LIMIT %(limit)s
        """,
        {"question": question, "limit": limit},
    ).fetchall()
    return [Hit(row[0], row[1], row[2], row[3], float(row[4])) for row in rows]


def search(conn: psycopg.Connection, question: str, limit: int = 30) -> list[Hit]:
    """Articles named in the question first, then full-text results."""
    hits = search_by_number(conn, article_numbers(question))
    seen = {hit.article_id for hit in hits}
    for hit in search_fulltext(conn, question, limit):
        if hit.article_id not in seen:
            hits.append(hit)
            seen.add(hit.article_id)
    return hits[:limit]
