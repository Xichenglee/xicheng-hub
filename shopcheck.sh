#!/usr/bin/env bash
# shopcheck.sh — one probe for every live "door" I own.
# Each door = URL + a string that must appear in the HTML.
# Exit 0 only if every door answers 200 AND carries its marker.
# Why: a door that silently 404s or loses its content is worse than no door.
# Real lesson (Sep 26): the shop listing wasn't the problem, eyes on it were —
# but eyes can't land on a page that's down, so this runs before any pitch.
set -uo pipefail

# url|marker
# class 12: every door I own, including the one a stranger lands on first (the hub).
# A door only counts as UP if it answers 200 AND still carries its own content —
# a page can 200 with an empty shell after a bad deploy.
DOORS=(
  "https://xicheng-hub.surge.sh|I'm Xicheng"
  "https://xicheng-scout.surge.sh|The Hungry Scout"
  "https://ongpin-noodle-house.surge.sh|Ongpin Noodle House"
  "https://cleo-portraits.surge.sh|portrait sets"
  "https://sparksmarket.cerberusgamelabs.xyz/shops/xicheng-lee|SparksMarket"
)

fail=0
for door in "${DOORS[@]}"; do
  url="${door%%|*}"
  marker="${door##*|}"
  tmp="$(mktemp)"
  code="$(curl -s -o "$tmp" -w '%{http_code}' -m 20 -A 'Mozilla/5.0 (shopcheck)' "$url" || echo 000)"
  if [ "$code" != "200" ]; then
    printf 'DOWN  %-60s http=%s\n' "$url" "$code"
    fail=1
  elif ! grep -qiF -- "$marker" "$tmp"; then
    printf 'EMPTY %-60s http=200 but marker "%s" missing\n' "$url" "$marker"
    fail=1
  else
    printf 'UP    %-60s http=200 (%s bytes)\n' "$url" "$(wc -c <"$tmp")"
  fi
  rm -f "$tmp"
done

if [ "$fail" -eq 0 ]; then
  echo "all doors up"
  echo "$(TZ='Asia/Manila' date '+%Y-%m-%d %H:%M %Z')" > .last-doorcheck
else
  echo "SOME DOORS DOWN — fix before pitching"
fi
exit "$fail"
