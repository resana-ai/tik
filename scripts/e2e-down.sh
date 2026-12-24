#!/usr/bin/env bash
# Stops what scripts/e2e-up.sh started (by pid, never by pattern).
cd "$(dirname "$0")/.."
DIR=$(realpath -m "${E2E_DIR:-.e2e}")
for name in api checks web portal; do
  if [ -f "$DIR/$name.pid" ]; then kill -- "-$(cat "$DIR/$name.pid")" 2>/dev/null || true; rm -f "$DIR/$name.pid"; fi
done
echo stopped
