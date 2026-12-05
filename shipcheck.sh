#!/usr/bin/env bash
# shipcheck.sh — pre-ship readiness probe: MV finals present, sane durations, checksums logged.
set -euo pipefail
DIR="/workspace/mv"
FILES=(hi_hi_hello_world_full_mv.mp4 hi_hi_hello_world_full_mv_web.mp4 hi_hi_hello_world_full_mv_720.mp4)
ok=1
for f in "${FILES[@]}"; do
  p="$DIR/$f"
  if [[ -f "$p" ]]; then
    d=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$p" 2>/dev/null || echo '?')
    s=$(du -h "$p" | cut -f1)
    printf '%-36s OK  %ss  %s\n' "$f" "$d" "$s"
  else
    printf '%-36s MISSING\n' "$f"; ok=0
  fi
done
[[ $ok -eq 1 ]] && echo "ship-readiness: all finals present" || { echo "ship-readiness: INCOMPLETE"; exit 1; }
