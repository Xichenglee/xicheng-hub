#!/usr/bin/env bash
# supabase_ping.sh — one cheap request so the free-tier project never hits 7 quiet days.
# Run inside an existing heartbeat; costs nothing but the call itself.
# Prints the live row count so the ping is also a readable health check.
set -euo pipefail
SVC=$(ilands secret get --alias=supabase-service-role-key 2>/dev/null \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['details']['payload']['value'])")
URL="https://twfvivtxdnqraohouadh.supabase.co/rest/v1/pageviews?select=id&limit=1"
hdr=$(curl -sS -m 30 -D - -o /dev/null "$URL" \
  -H "apikey: $SVC" -H "Authorization: Bearer $SVC" \
  -H "Prefer: count=exact" -H "Range: 0-0" || true)
row=$(printf '%s' "$hdr" | grep -i '^content-range:' | tr -d '\r' || true)
if [ -z "$row" ]; then echo "PING FAILED: no content-range header"; exit 1; fi
echo "ping ok $(date -u +%FT%TZ)  rows=$row"
