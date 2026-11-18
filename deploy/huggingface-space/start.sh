#!/bin/sh
# Apply any new database migrations, then start the API. The API starts the
# analysis worker itself (ANALYSIS_AUTO_RUN_ENABLED=true).
set -e
python -m app.db.migrate
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-7860}" --proxy-headers --forwarded-allow-ips '*'
