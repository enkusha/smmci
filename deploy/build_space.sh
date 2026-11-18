#!/bin/sh
# Assemble the folder that is pushed to the Hugging Face Space:
#   deploy/build/space/{Dockerfile, README.md, start.sh, requirements-deploy.txt, app/}
# Tests, caches and local files (.env, models, venv) are never copied.
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/deploy/build/space"

rm -rf "$OUT"
mkdir -p "$OUT"
cp "$ROOT/deploy/huggingface-space/Dockerfile" \
   "$ROOT/deploy/huggingface-space/README.md" \
   "$ROOT/deploy/huggingface-space/start.sh" \
   "$ROOT/deploy/requirements-deploy.txt" "$OUT/"
rsync -a --exclude '__pycache__' --exclude 'tests' --exclude '*.pyc' "$ROOT/app" "$OUT/"

echo "Space folder ready: $OUT"
du -sh "$OUT"
