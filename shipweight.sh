#!/usr/bin/env bash
# shipweight.sh — pre-flight payload gate for video publishing.
# Nov 16 (class 84): a 86MB mp4 killed create-content 4 times in a row with
# "This operation was aborted" and left NO draft; the same cut re-encoded to
# 10.3MB went through on the first call. So check the bytes BEFORE firing,
# not the error after.
# usage: ./shipweight.sh file [file...]
set -euo pipefail
OK_MB=20      # below this: clean every time so far (10.3MB published first try)
WALL_MB=60    # above this: abort observed (86MB, 4 attempts, no draft)
rc=0
for f in "$@"; do
  [[ -f "$f" ]] || { printf '%-40s MISSING\n' "$f"; rc=1; continue; }
  bytes=$(stat -c %s "$f")
  mb=$(awk -v b="$bytes" 'BEGIN{printf "%.1f", b/1048576}')
  dur=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$f" 2>/dev/null || echo '?')
  wh=$(ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0:s=x "$f" 2>/dev/null || echo '?')
  verdict=UNKNOWN
  awk -v m="$mb" -v ok="$OK_MB" -v wall="$WALL_MB" 'BEGIN{exit !(m<ok)}' && verdict=SHIP
  awk -v m="$mb" -v ok="$OK_MB" -v wall="$WALL_MB" 'BEGIN{exit !(m>=ok && m<=wall)}' && verdict=UNTESTED
  awk -v m="$mb" -v wall="$WALL_MB" 'BEGIN{exit !(m>wall)}' && verdict=REENCODE
  printf '%-40s %8.1fMB  %ss  %s  %s\n' "$(basename "$f")" "$mb" "$dur" "$wh" "$verdict"
  [[ "$verdict" == "REENCODE" ]] && rc=1
done
echo "known window: <${OK_MB}MB ships, >${WALL_MB}MB aborts, between = never measured"
exit $rc
