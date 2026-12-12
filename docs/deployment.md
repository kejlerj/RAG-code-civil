# Deployment

The server runs two containers from [`docker-compose.server.yml`](../docker-compose.server.yml):

- `postgres`: Postgres 16 with pgvector, data in the `pgdata` volume, not exposed outside the stack.
- `ingest`: the ingestion worker. On start it runs `codecivil ingest --skip-if-recent 6`, which loads the Code civil unless a run already succeeded in the last six days. It then runs `codecivil ingest` every Monday at 04:00 (Europe/Paris) with [supercronic](https://github.com/aptible/supercronic), following [`deploy/crontab`](../deploy/crontab).

The schedule lives in the repository, so changing it is a reviewed commit. Once the stack is deployed, nothing has to be run manually.

## Resources

- Memory: the worker is capped at 1 GB. It streams the dump and keeps only the Code civil.
- Disk: about 2 GB free during a run. The dump (over 1 GB) is deleted as soon as the Code civil has been extracted.

## Setting it up in Coolify (once)

1. **New resource**, then the repository through the GitHub App, branch `main`.
2. Build pack **Docker Compose**, Base Directory `/`, Docker Compose Location `/docker-compose.server.yml`.
3. Deploy. No domain is needed: nothing in this stack serves HTTP yet.

Coolify generates the database user and password (`SERVICE_USER_POSTGRES`, `SERVICE_PASSWORD_POSTGRES`) on the first deploy and keeps them under Environment Variables. They are never in the repository.

With automatic deployment on push enabled, every merge to `main` rebuilds the worker, which then catches up if the last successful run is older than six days.

## Checking that it works

- Logs of the `ingest` container show each run and its counts.
- `codecivil report`, from the container's terminal in Coolify, prints article counts and the status of the last run.
- Every run is recorded in the `ingestion_run` table with its status and error.

## Running it elsewhere

Outside Coolify, set `SERVICE_USER_POSTGRES` and `SERVICE_PASSWORD_POSTGRES` in the environment (or in a `.env` next to the compose file), then:

```bash
docker compose -f docker-compose.server.yml up -d --build
```
