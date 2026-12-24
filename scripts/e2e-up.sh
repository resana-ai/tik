#!/usr/bin/env bash
# The e2e profile: Tik's API with an in-process stand-in for Core and a mock sign-in, the checks worker, the
# employer panel (:3900) and the portal (:3910). The Playwright suites run against it (README, "Tests").
#   TIK_DATABASE_URL   postgresql+asyncpg://… (an empty database; this script migrates it)
#   E2E_DIR            where logs and pids go (default .e2e)
set -euo pipefail
cd "$(dirname "$0")/.."
: "${TIK_DATABASE_URL:?set TIK_DATABASE_URL}"
DIR=$(realpath -m "${E2E_DIR:-.e2e}"); mkdir -p "$DIR"
export NO_PROXY="${NO_PROXY:-},localhost,127.0.0.1,.localhost" no_proxy="${no_proxy:-},localhost,127.0.0.1,.localhost"
export TIK_ENV=dev TIK_PORT=${TIK_PORT:-8900} TIK_PUBLIC_URL=${TIK_PUBLIC_URL:-http://localhost:3900} TIK_PORTAL_URL=${TIK_PORTAL_URL:-http://localhost:3910}
export TIK_CREDENTIALS_BASE_URL=${TIK_CREDENTIALS_BASE_URL:-http://localhost:3900/api} TIK_ISSUER_HOST=${TIK_ISSUER_HOST:-localhost:3900}
export TIK_SECRET_KEY=${TIK_SECRET_KEY:-dev-only-secret-key-for-the-e2e-profile-0000} TIK_INTERNAL_TOKEN=${TIK_INTERNAL_TOKEN:-dev-only-internal-token-for-the-e2e-profile-00}
export TIK_MCP_ALLOWED_HOSTS='["localhost","localhost:8900","127.0.0.1:8900"]'
python_run() { uv run --frozen python "$@"; }
python_run -m tik_api.migrate upgrade head
setsid uv run --frozen python deploy/dev/dev_api.py >"$DIR/api.log" 2>&1 < /dev/null & echo $! >"$DIR/api.pid"
TIK_CHECKS_API_URL=http://localhost:${TIK_PORT} TIK_CHECKS_INTERNAL_TOKEN="$TIK_INTERNAL_TOKEN" TIK_CHECKS_ALLOW_SANDBOX=true TIK_CHECKS_METRICS_PORT=8901 \
  setsid uv run --frozen python -m tik_checks >"$DIR/checks.log" 2>&1 < /dev/null & echo $! >"$DIR/checks.pid"
OIDC="http://localhost:${TIK_PORT}/oidc"
export API_INTERNAL_URL="http://localhost:${TIK_PORT}" OIDC_ISSUER="$OIDC" OIDC_PUBLIC_ISSUER="$OIDC"
if [ "${E2E_PROD_BUILD:-}" = "1" ]; then START="start"; else START="dev"; fi
(cd apps/web && APP_URL=http://localhost:3900 OIDC_CLIENT_ID=tik-web setsid pnpm "$START" -p 3900 >"$DIR/web.log" 2>&1 < /dev/null & echo $! >"$DIR/web.pid")
(cd apps/portal && APP_URL=http://localhost:3910 WEB_URL=http://localhost:3900 OIDC_CLIENT_ID=tik-portal setsid pnpm "$START" -p 3910 >"$DIR/portal.log" 2>&1 < /dev/null & echo $! >"$DIR/portal.pid")
for url in "http://localhost:${TIK_PORT}/readyz" http://localhost:3900/api/healthz http://localhost:3910/api/healthz; do
  for _ in $(seq 1 120); do curl -fsS --noproxy '*' "$url" >/dev/null 2>&1 && break; sleep 1; done
  curl -fsS --noproxy '*' "$url" >/dev/null && echo "up: $url"
done
