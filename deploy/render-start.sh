#!/bin/sh
# Render start command: apply new migrations, then serve the API on Render's port.
# The analysis worker is not started here (ANALYSIS_AUTO_RUN_ENABLED=false);
# it runs on another machine against the same database.
set -e
python -m app.db.migrate
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-10000}" --proxy-headers --forwarded-allow-ips '*'
