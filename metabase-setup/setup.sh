#!/bin/sh
set -e

command -v apk > /dev/null 2>&1 && apk add --no-cache curl jq > /dev/null 2>&1 || true

METABASE_URL="${METABASE_URL:-http://metabase:3000}"
ADMIN_EMAIL="${MB_ADMIN_EMAIL:?MB_ADMIN_EMAIL is required}"
ADMIN_PASSWORD="${MB_ADMIN_PASSWORD:?MB_ADMIN_PASSWORD is required}"

echo "[setup] Metabase is healthy. Starting pre-configuration..."

# Try logging in first (idempotent: setup may have already been done)
SESSION=$(curl -sf -X POST "$METABASE_URL/api/session" \
  -H "Content-Type: application/json" \
  -d "{\"username\":\"$ADMIN_EMAIL\",\"password\":\"$ADMIN_PASSWORD\"}" \
  | jq -r '.id // empty' 2>/dev/null || true)

if [ -z "$SESSION" ]; then
  echo "[setup] First-time setup: creating admin account..."
  SETUP_TOKEN=$(curl -sf "$METABASE_URL/api/session/properties" | jq -r '."setup-token" // empty')

  if [ -z "$SETUP_TOKEN" ]; then
    echo "[setup] ERROR: Cannot get setup token and cannot login. Exiting."
    exit 1
  fi

  SESSION=$(curl -sf -X POST "$METABASE_URL/api/setup" \
    -H "Content-Type: application/json" \
    -d "{
      \"token\": \"$SETUP_TOKEN\",
      \"user\": {
        \"email\": \"$ADMIN_EMAIL\",
        \"password\": \"$ADMIN_PASSWORD\",
        \"first_name\": \"Admin\",
        \"last_name\": \"User\",
        \"site_name\": \"Metabase\"
      },
      \"database\": null,
      \"prefs\": {\"site_name\": \"Metabase\", \"allow_tracking\": false}
    }" | jq -r '.id // empty')
fi

if [ -z "$SESSION" ]; then
  echo "[setup] ERROR: Could not obtain session token. Exiting."
  exit 1
fi

echo "[setup] Authenticated. Checking if Elections database is already registered..."
DBS=$(curl -sf "$METABASE_URL/api/database" -H "X-Metabase-Session: $SESSION")

if echo "$DBS" | jq -e '.data[] | select(.name == "Elections")' > /dev/null 2>&1; then
  echo "[setup] Elections database already configured. Nothing to do."
  exit 0
fi

PG_HOST="${PG_HOST:-postgres}"
PG_PORT="${PG_PORT:-5432}"
PG_DB="${PG_DB:-elections}"
PG_USER="${PG_USER:-metabase}"
PG_PASSWORD="${PG_PASSWORD:-metabase}"
PG_SSL="${PG_SSL:-false}"

echo "[setup] Registering Elections database (host: $PG_HOST)..."
curl -sf -X POST "$METABASE_URL/api/database" \
  -H "Content-Type: application/json" \
  -H "X-Metabase-Session: $SESSION" \
  -d "{
    \"engine\": \"postgres\",
    \"name\": \"Elections\",
    \"details\": {
      \"host\": \"$PG_HOST\",
      \"port\": $PG_PORT,
      \"dbname\": \"$PG_DB\",
      \"user\": \"$PG_USER\",
      \"password\": \"$PG_PASSWORD\",
      \"ssl\": $PG_SSL
    }
  }" > /dev/null

echo "[setup] Done! Elections database registered in Metabase."
