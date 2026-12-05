#!/usr/bin/env bash
# Download from the xicheng vault bucket. Usage: supabase_download.sh <remote-path> [local-file]
set -euo pipefail
CREDS=/workspace/secrets/supabase_creds.txt
[ -f "$CREDS" ] || { echo "creds missing: $CREDS"; exit 1; }
source "$CREDS"
REMOTE="${1:?usage: supabase_download.sh <remote-path> [local-file]}"
LOCAL="${2:-$(basename "$REMOTE")}"
curl -sS -m 300 "$PROJECT_URL/storage/v1/object/$REMOTE" \
  -H "Authorization: Bearer $SERVICE_ROLE_KEY" \
  -o "$LOCAL"
echo "saved -> $LOCAL"
