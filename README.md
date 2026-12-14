# RAG Code civil

[![CI](https://github.com/kejlerj/RAG-code-civil/actions/workflows/ci.yml/badge.svg)](https://github.com/kejlerj/RAG-code-civil/actions/workflows/ci.yml)

A research assistant for the **French Civil Code** (*Code civil*). Ask a question in plain language and it answers by citing the exact articles, or says it doesn't know when no article applies. Questions can be asked in any language; answers cite the original French text.

> **Disclaimer**: this is a legal research tool, not legal advice. Answers may be incomplete or wrong. Always check the text in force on [Légifrance](https://www.legifrance.gouv.fr) and consult a legal professional.

V1 uses no RAG framework or library (no LangChain, no LlamaIndex): retrieval (full-text + vector search, rank fusion, reranking) and prompting are implemented directly in the codebase, and every improvement is measured against an evaluation set replayed in CI.

## Roadmap

| Phase | Scope | Status |
| --- | --- | --- |
| 0 · Foundations | Postgres schema, LEGI ingestion of the Code civil, tests, CI | In review |
| 1 · Retrieval + evals | Question set, hybrid search, reranker, Recall@5 in CI | In progress: chunks and full-text search |
| 2 · Reliable answers | Generation, verified citations, "I don't know" threshold, guardrails | Planned |
| 3 · Public demo | Hosted demo, rate limiting, observability, cost per request | Planned |
| 4 · Analysis agent | Flags articles that may be obsolete, redundant or contradictory, with human review | Planned |

## Data

Texts come from **LEGI**, the official database of consolidated French legislation published by the DILA (the French government's legal information office), under the [Licence Ouverte 2.0](https://www.etalab.gouv.fr/licence-ouverte-open-licence/) open licence: [dataset page](https://www.data.gouv.fr/datasets/legi-codes-lois-et-reglements-consolides). The legally binding text remains the one published in the *Journal officiel*.

LEGI keeps every version of each article (in force, amended, repealed) with its dates and its links to other texts. The project stores all versions: search only uses those in force, and the history feeds the analysis agent in phase 4.

## Ingestion

```
LEGI dump (> 1 GB)  ──►  streamed extraction of the Code civil only  ──►  XML parsing  ──►  Postgres
```

1. `download` fetches the latest full dump from `echanges.dila.gouv.fr` and extracts only the Code civil article files (`LEGITEXT000006070721`), streaming the archive instead of unpacking it.
2. `load` parses each file: number, status, dates, text, links, and the hierarchy (book > title > chapter…) using the heading in force when each version started.
3. Writes are idempotent: a content hash skips versions that have not changed.
4. Each run is recorded in `ingestion_run` with its status, counts and error, so a failed run is visible in `report`.

On the server, ingestion runs by itself every Monday in a worker container next to Postgres, and catches up on start if the last successful run is older than six days. See [docs/deployment.md](docs/deployment.md).

## Search

Each in-force article becomes one chunk, the unit an answer cites. The rare articles over 400 words are split between paragraphs, never inside one, and every chunk starts with the article number and its place in the code (book > title > chapter), so a question about "la responsabilité" also finds articles whose chapter carries the word. Chunks are rebuilt only for articles whose content changed.

`codecivil search "question"` returns the articles named in the question ("article 1240") first, then full-text matches:

- Postgres full-text search with French stemming and accent folding, so "fidelite" finds "fidélité".
- The words of the question are OR-ed: a question in plain language rarely contains every word of the article it is about.
- The rank is normalised by the log of the chunk length, so long articles do not win on word count alone.

Full-text search is the baseline that the evaluation set will measure; semantic search and reranking come next.

## Design decisions

- **Postgres for everything.** Articles, links, full-text and (from phase 1) vectors live in one database, so retrieval is a SQL query and there is no second store to keep in sync.
- **All versions, not just the current text.** Each article version is a row keyed by its LEGI id with its dates, so the history needed by the analysis agent comes for free.
- **Safe re-runs.** Loads are idempotent (content hash), a full load refuses to delete more than 5% of the stored versions, and deletions are skipped whenever a file failed to parse.
- **Fail early.** `ingest` checks its configuration before downloading the dump, and parse errors name the file and are reported together instead of stopping at the first one.
- **Scheduled on the server, defined in the repository.** The weekly run is a cron entry in [`deploy/crontab`](deploy/crontab), not a setting in a hosting dashboard, and the database is never exposed outside the server.
- **Plain SQL migrations.** Versioned `.sql` files shipped inside the package; each phase adds its own tables when it needs them.

## Run locally

Requirements: [uv](https://docs.astral.sh/uv/) and Docker.

```bash
cp .env.example .env  # then set your own password
make install          # Python dependencies
make db               # Postgres + pgvector in Docker
make migrate          # create the schema
make ingest           # download LEGI and load the Code civil (takes a few minutes)
make report           # article counts by status and data quality checks
```

Credentials live only in `.env`, which is git-ignored. The values in `.env.example` are placeholders for local development; production credentials are generated on the server by Coolify, never committed. The throwaway credentials in [`ci.yml`](.github/workflows/ci.yml) only exist inside the temporary test database of each CI run.

To try it without downloading the dump: `uv run codecivil load --dir tests/fixtures/legi`, then `uv run codecivil search "réparer le dommage causé à autrui"`.

## Development

```bash
make lint             # ruff (format + lint) and strict mypy
make test             # pytest; database tests need TEST_DATABASE_URL (a database whose name ends in _test)
```

## Layout

```
src/codecivil_rag/
├── ingestion/        # download.py, parse_legi.py, load.py, models.py
├── migrations/       # versioned SQL schema
├── indexing.py       # articles → chunks
├── retrieval.py      # search
├── db.py             # migration runner
├── config.py         # settings from environment variables
└── cli.py            # `codecivil` command
tests/                # unit and integration tests, real LEGI fixtures
deploy/               # worker schedule and start script
docs/                 # deployment notes
```

## License

Code under the MIT license. LEGI data: DILA, Licence Ouverte 2.0.
