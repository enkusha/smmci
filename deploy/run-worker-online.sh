#!/bin/sh
# Run the analysis worker on this computer against the ONLINE database (Neon).
# It loads the fine-tuned model, then processes every analysis run that the
# online system queues. Stop it with Ctrl+C.
#
#   sh deploy/run-worker-online.sh
set -e
cd "$(dirname "$0")/.."
DATABASE_URL="$(venv/bin/python -c "from dotenv import dotenv_values; print(dotenv_values('deploy/.env.production')['DATABASE_URL'])")"
export DATABASE_URL
export ANALYSIS_REQUIRE_BRAND_MENTION=false
echo "Analysis worker connected to the online database. Leave this window open; Ctrl+C stops it."
exec venv/bin/python -m app.workers.analysis_worker --batch-size 32 --poll-interval 10
