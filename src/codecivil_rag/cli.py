import argparse
import sys
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg

from codecivil_rag.config import Settings, get_settings
from codecivil_rag.db import migrate
from codecivil_rag.indexing import refresh_chunks
from codecivil_rag.ingestion.download import download_latest_dump, extract_articles
from codecivil_rag.ingestion.load import (
    UnsafeDeletionError,
    fail_run,
    finish_run,
    last_success,
    load_articles,
    start_run,
)
from codecivil_rag.ingestion.parse_legi import ParseFailure, iter_articles
from codecivil_rag.retrieval import search


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="codecivil", description="Code civil RAG tooling")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate", help="apply SQL migrations")
    download = commands.add_parser("download", help="download LEGI and extract the Code civil")
    download.add_argument("--archive", type=Path, help="use an already downloaded LEGI archive")
    load = commands.add_parser("load", help="parse extracted articles and load them")
    load.add_argument("--dir", type=Path, help="directory of LEGIARTI*.xml files")
    load.add_argument(
        "--full",
        action="store_true",
        help="full load: delete versions missing from the source",
    )
    ingest = commands.add_parser("ingest", help="download, then full load")
    ingest.add_argument(
        "--skip-if-recent",
        type=float,
        metavar="DAYS",
        help="do nothing if a run succeeded less than DAYS days ago",
    )
    commands.add_parser("report", help="database statistics")
    search_command = commands.add_parser("search", help="find the articles matching a question")
    search_command.add_argument("question")
    search_command.add_argument("-k", type=int, default=5, help="number of articles to show")
    args = parser.parse_args(argv)

    settings = get_settings()
    if args.command == "download":
        _download(settings, args.archive)
        return 0

    if not settings.database_url:
        parser.error("DATABASE_URL is not set (see .env.example)")
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        migrate(conn)
        if args.command == "migrate":
            return 0
        if args.command == "report":
            _report(conn)
            return 0
        if args.command == "search":
            _search(conn, args.question, args.k)
            return 0
        if args.command == "ingest":
            if args.skip_if_recent is not None and _recent(conn, args.skip_if_recent):
                print(f"a run succeeded less than {args.skip_if_recent} days ago, skipping")
                return 0
            return _load(conn, settings, settings.articles_dir, full=True, download=True)
        return _load(conn, settings, args.dir or settings.articles_dir, full=args.full)


def _recent(conn: psycopg.Connection, days: float) -> bool:
    last = last_success(conn)
    return last is not None and datetime.now(UTC) - last < timedelta(days=days)


def _download(settings: Settings, archive: Path | None) -> None:
    downloaded = archive is None
    if archive is None:
        print(f"downloading the latest dump from {settings.legi_base_url}")
        archive = download_latest_dump(settings.legi_base_url, settings.raw_dir)
    count = extract_articles(archive, settings.articles_dir)
    print(f"{count} Code civil article files extracted to {settings.articles_dir}")
    if downloaded:
        archive.unlink()


def _load(
    conn: psycopg.Connection,
    settings: Settings,
    directory: Path,
    full: bool,
    download: bool = False,
) -> int:
    run_id = start_run(conn, settings.legi_base_url if download else str(directory))
    failures: list[ParseFailure] = []
    try:
        if download:
            _download(settings, None)
        articles = list(iter_articles(directory, failures=failures))
        # Files that failed to parse would look like deleted articles: never delete then.
        report = load_articles(conn, articles, delete_missing=full and not failures)
        index_report = refresh_chunks(conn)
    except Exception as exc:
        fail_run(conn, run_id, str(exc))
        if isinstance(exc, UnsafeDeletionError):
            print(f"load aborted: {exc}", file=sys.stderr)
            return 1
        raise

    finish_run(conn, run_id, report)
    print(f"load finished: {report}")
    print(f"index refreshed: {index_report}")
    if not failures:
        return 0
    message = f"{len(failures)} files could not be parsed, deletions skipped"
    fail_run(conn, run_id, message)
    print(message, file=sys.stderr)
    for failure in failures[:20]:
        print(f"  {failure.path}: {failure.message}", file=sys.stderr)
    return 1


def _search(conn: psycopg.Connection, question: str, k: int) -> None:
    hits = search(conn, question, limit=k)
    if not hits:
        print("no matching article")
    for rank, hit in enumerate(hits, start=1):
        header, _, body = hit.content.partition("\n")
        body = body.replace("\n", " ")
        print(f"{rank}. article {hit.num}  (score {hit.score:.3f})")
        print(f"   {header.removeprefix(f'Code civil, article {hit.num}. ')}")
        print(f"   {body[:200]}{'…' if len(body) > 200 else ''}")


def _report(conn: psycopg.Connection) -> None:
    statuses: Counter[str] = Counter(
        dict(conn.execute("SELECT status, count(*) FROM article_version GROUP BY status"))
    )
    print(f"article versions: {sum(statuses.values())}")
    for status, count in statuses.most_common():
        print(f"  {status:<20} {count}")
    no_hierarchy = conn.execute(
        "SELECT count(*) FROM article_version WHERE status = 'VIGUEUR' AND hierarchy = '[]'"
    ).fetchone()
    no_text = conn.execute(
        "SELECT count(*) FROM article_version WHERE status = 'VIGUEUR' AND text = ''"
    ).fetchone()
    last_run = conn.execute(
        "SELECT status, started_at, error FROM ingestion_run ORDER BY started_at DESC LIMIT 1"
    ).fetchone()
    print(f"in-force articles without hierarchy: {no_hierarchy[0] if no_hierarchy else 0}")
    print(f"in-force articles without text: {no_text[0] if no_text else 0}")
    chunks = conn.execute("SELECT count(*), count(DISTINCT article_id) FROM chunk").fetchone()
    if chunks is not None:
        print(f"chunks: {chunks[0]} for {chunks[1]} in-force articles")
    if last_run is None:
        print("last ingestion: never")
    else:
        status, started_at, error = last_run
        print(f"last ingestion: {status} at {started_at}" + (f" ({error})" if error else ""))


if __name__ == "__main__":
    sys.exit(main())
