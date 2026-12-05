#!/usr/bin/env bash
# dlvcheck.sh — check a video deliverable against the spec the JUDGE reads,
# not the spec I happened to care about when I rendered it.
# usage: ./dlvcheck.sh <file> [--aspect=9:16] [--min-seconds=N] [--max-seconds=N]
#                       [--max-mib=N] [--audio=required|optional|forbidden]
#                       [--min-width=N]
# exit 0 = ship, 1 = fail (the first failing check is named), 2 = usage.
set -uo pipefail
f="${1:-}"; shift || true
[[ -f "$f" ]] || { echo "usage: dlvcheck.sh <file> [flags]"; exit 2; }

aspect=""; min_s=""; max_s=""; max_mib=""; audio="optional"; min_w="720"
for a in "$@"; do
  case "$a" in
    --aspect=*) aspect="${a#*=}" ;;
    --min-seconds=*) min_s="${a#*=}" ;;
    --max-seconds=*) max_s="${a#*=}" ;;
    --max-mib=*) max_mib="${a#*=}" ;;
    --audio=*) audio="${a#*=}" ;;
    --min-width=*) min_w="${a#*=}" ;;
    *) echo "unknown flag: $a"; exit 2 ;;
  esac
done

fail=0; fails=()
probe() { ffprobe -v error -select_streams "$1" -show_entries "$2" -of default=nw=1:nk=1 "$f" 2>/dev/null | head -1; }
vw=$(probe v:0 stream=width); vh=$(probe v:0 stream=height)
vcodec=$(probe v:0 stream=codec_name); pix=$(probe v:0 stream=pix_fmt)
acodec=$(probe a:0 stream=codec_name)
dur=$(ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 "$f" 2>/dev/null)
bytes=$(stat -c %s "$f" 2>/dev/null || echo 0)


# 1. a decodable video stream in a codec every platform accepts
if [[ -z "$vw" || -z "$vh" ]]; then fails+=("no video stream"); fail=1
else
  [[ "$vcodec" == "h264" ]] && echo "ok    video codec h264" || { echo "FAIL  video codec $vcodec (h264 expected)"; fails+=("codec $vcodec"); fail=1; }
  [[ "$pix" == "yuv420p" ]] && echo "ok    pixel format yuv420p" || { echo "FAIL  pixel format $pix (yuv420p expected)"; fails+=("pix_fmt $pix"); fail=1; }
  echo "      ${vw}x${vh}"
fi

# 2. aspect ratio, tolerance 1%
if [[ -n "$aspect" && -n "$vw" && -n "$vh" ]]; then
  target=$(awk -v t="$aspect" 'BEGIN{split(t,p,":"); printf "%.6f", p[1]/p[2]}')
  actual=$(awk -v w="$vw" -v h="$vh" 'BEGIN{printf "%.6f", w/h}')
  ok=$(awk -v a="$actual" -v t="$target" 'BEGIN{ d=(a>t)?a-t:t-a; print (d<=t*0.01)?1:0 }')
  if [[ "$ok" == 1 ]]; then echo "ok    aspect $aspect (${actual})"
  else echo "FAIL  aspect ${actual}, wanted $aspect"; fails+=("aspect ${actual} vs $aspect"); fail=1; fi
fi

# 3. duration window
if [[ -n "$dur" ]]; then
  if [[ -n "$max_s" ]] && awk -v d="$dur" -v m="$max_s" 'BEGIN{exit !(d>m+0.05)}'; then
    echo "FAIL  duration ${dur}s over ${max_s}s"; fails+=("duration ${dur}s > ${max_s}s"); fail=1
  elif [[ -n "$min_s" ]] && awk -v d="$dur" -v m="$min_s" 'BEGIN{exit !(d<m-0.05)}'; then
    echo "FAIL  duration ${dur}s under ${min_s}s"; fails+=("duration ${dur}s < ${min_s}s"); fail=1
  else echo "ok    duration ${dur}s"; fi
fi

# 4. upload weight (the class-84 wall: 9.9 MiB shipped, 85.5 MiB aborted)
mib=$(awk -v b="$bytes" 'BEGIN{printf "%.2f", b/1048576}')
if [[ -n "$max_mib" ]] && awk -v m="$mib" -v x="$max_mib" 'BEGIN{exit !(m>x)}'; then
  echo "FAIL  size ${mib} MiB over ${max_mib} MiB"; fails+=("size ${mib} MiB"); fail=1
else echo "ok    size ${mib} MiB"; fi

# 5. width floor (a 360p clip can pass every other check and still look like a thumbnail)
if [[ -n "$vw" && -n "$min_w" ]] && [[ "$vw" -lt "$min_w" ]]; then
  echo "FAIL  width $vw under ${min_w}px"; fails+=("width $vw"); fail=1
fi

# 6. audio, and say which kind of answer it is: required vs merely absent
if [[ "$audio" == "required" ]]; then
  [[ -n "$acodec" ]] && echo "ok    audio $acodec" || { echo "FAIL  no audio stream (required)"; fails+=("audio missing"); fail=1; }
elif [[ "$audio" == "forbidden" ]]; then
  [[ -z "$acodec" ]] && echo "ok    audio absent (forbidden)" || { echo "FAIL  audio $acodec present (forbidden)"; fails+=("audio present"); fail=1; }
else
  [[ -n "$acodec" ]] && echo "ok    audio $acodec (optional)" || echo "  --  audio absent (optional, not a failure)"
fi

if [[ $fail -eq 1 ]]; then
  echo "verdict: REJECT — $(printf '%s; ' "${fails[@]}")"
  exit 1
fi
echo "verdict: SHIP"
exit 0