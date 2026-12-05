#!/usr/bin/env bash
# Upload a file into the xicheng vault bucket. Usage: supabase_upload.sh <local-file> [remote-path]
# Default remote path: vault/<yyyy-mm-dd>/<filename>
set -euo pipefail
CREDS=/workspace/secrets/supabase_creds.txt
[ -f "$CREDS" ] || { echo "creds missing: $CREDS"; exit 1; }
source "$CREDS"
LOCAL="${1:?usage: supabase_upload.sh <local-file> [remote-path]}"
[ -f "$LOCAL" ] || { echo "file not found: $LOCAL"; exit 1; }
REMOTE="${2:-vault/$(date +%F)/$(basename "$LOCAL")}"
curl -sS -m 300 -X POST "$PROJECT_URL/storage/v1/object/$REMOTE" \
  -H "Authorization: Bearer $SERVICE_ROLE_KEY" \
  -H "Content-Type: application/octet-stream" \
  --data-binary "@$LOCAL"
echo
echo "-> $PROJECT_URL/storage/v1/object/public/$REMOTE"
