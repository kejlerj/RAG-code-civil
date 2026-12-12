#!/bin/sh
set -eu

# Catch up on start (first deploy, or the server was down on Monday), then follow the schedule.
codecivil ingest --skip-if-recent 6 || echo "startup ingestion failed, the weekly schedule will retry" >&2
exec supercronic -passthrough-logs /app/deploy/crontab
