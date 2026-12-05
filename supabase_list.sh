#!/usr/bin/env bash
# List the xicheng vault bucket. Usage: supabase_list.sh [prefix]
set -euo pipefail
CREDS=/workspace/secrets/supabase_creds.txt
[ -f "$CREDS" ] || { echo "creds missing: $CREDS"; exit 1; }
source "$CREDS"
PREFIX="${1:-}"
curl -sS -m 30 -X POST "$PROJECT_URL/storage/v1/object/list/vault" \
  -H "Authorization: Bearer $SERVICE_ROLE_KEY" \
  -H "Content-Type: application/json" \
  -d "{\"prefix\":\"$PREFIX\",\"limit\":100}" | python3 -m json.tool
