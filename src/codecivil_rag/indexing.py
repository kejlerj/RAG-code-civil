from dataclasses import dataclass

import psycopg

MAX_CHUNK_WORDS = 400


@dataclass(frozen=True)
class Chunk:
    article_id: str
    position: int
    num: str
    content: str

    @property
    def id(self) -> str:
        return f"{self.article_id}#{self.position}"


@dataclass
class IndexReport:
    indexed: int = 0
    chunks: int = 0
    removed: int = 0

    def __str__(self) -> str:
        return (
            f"{self.indexed} articles indexed into {self.chunks} chunks, "
            f"{self.removed} articles removed from the index"
        )


def split_text(text: str, max_words: int = MAX_CHUNK_WORDS) -> list[str]:
    # A paragraph longer than max_words stays whole: cutting inside one would
    # separate a rule from its conditions.
    parts: list[list[str]] = []
    words = 0
    for paragraph in text.split("\n"):
        size = len(paragraph.split())
        if parts and words + size <= max_words:
            parts[-1].append(paragraph)
            words += size
        else:
            parts.append([paragraph])
            words = size
    return ["\n".join(part) for part in parts]


def build_chunks(
    article_id: str, num: str, breadcrumb: str, text: str, max_words: int = MAX_CHUNK_WORDS
) -> list[Chunk]:
    header = f"Code civil, article {num}."
    if breadcrumb:
        header += f" {breadcrumb.rstrip('.')}."
    return [
        Chunk(article_id, position, num, f"{header}\n{part}")
        for position, part in enumerate(split_text(text, max_words))
    ]


def refresh_chunks(conn: psycopg.Connection) -> IndexReport:
    report = IndexReport()
    with conn.transaction():
        stale = conn.execute(
            """
            SELECT a.id, a.num, a.breadcrumb, a.text, a.content_hash
            FROM article_version a
            WHERE a.status = 'VIGUEUR'
              AND NOT EXISTS (
                  SELECT 1 FROM chunk c
                  WHERE c.article_id = a.id AND c.source_hash = a.content_hash
              )
            """
        ).fetchall()
        removed = conn.execute(
            """
            DELETE FROM chunk c USING article_version a
            WHERE c.article_id = a.id AND a.status <> 'VIGUEUR'
            RETURNING c.article_id
            """
        ).fetchall()
        report.removed = len({row[0] for row in removed})
        for article_id, num, breadcrumb, text, content_hash in stale:
            conn.execute("DELETE FROM chunk WHERE article_id = %s", (article_id,))
            chunks = build_chunks(article_id, num, breadcrumb, text)
            with conn.cursor() as cursor:
                cursor.executemany(
                    "INSERT INTO chunk (id, article_id, position, num, content, source_hash)"
                    " VALUES (%s, %s, %s, %s, %s, %s)",
                    [
                        (c.id, c.article_id, c.position, c.num, c.content, content_hash)
                        for c in chunks
                    ],
                )
            report.indexed += 1
            report.chunks += len(chunks)
    return report
