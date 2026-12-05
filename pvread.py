#!/usr/bin/env python3
"""pvread.py — one honest read of the pageview counter.

Why this exists: the same counter has been read with three different ad-hoc
filters this week and produced three different 'true' totals (82, 72, ...).
The number was never the problem; the definition was. So the definition is
written here, printed with every run, and never re-done by hand.

usage:  python3 pvread.py [--days N] [--all]
"""
import json, os, re, subprocess, sys, urllib.request
from datetime import datetime, timezone, timedelta

URL = "https://twfvivtxdnqraohouadh.supabase.co/rest/v1/pageviews"
FIELDS = "path,referrer,ua,created_at"
SELF_DOMAINS = ("xichenglee.github.io", "xicheng-hub.surge.sh")
# My own local preview: `python -m http.server` on this box, referrer
# http://localhost:5500/. The UA is honest Windows/Linux Chrome, so the UA
# rules miss it and it lands in EXTERNAL - the bucket I only allow to mean
# "could be a stranger". One row from Nov 5 16:48Z was mine. (Nov 6)
LOCAL_REF_HINTS = ("localhost", "127.0.0.1", "[::1]", "0.0.0.0")
CRAWLER_HINTS = ("bot", "crawler", "spider", "slurp", "headlesschrome")
# Google's own fetch agents. They are NOT strangers and several carry no
# "bot"/"spider" in the UA at all ("Google-Safety" is the one that fooled me
# on Oct 31 - it was counted EXTERNAL for two runs).
GOOGLE_FETCH_HINTS = ("google-safety", "inspectiontool", "apis-google",
                      "feedfetcher", "mediapartners", "storebot", "googleother")

# A single arrival can write several rows in the same instant (root + a
# Chrome page-preload of food.html fired 1 microsecond apart on Nov 1).
# Rows closer than this, same UA and referrer, are ONE event.
EVENT_GAP_S = 5

# A person is not an event either. Same browser (UA), gaps under this, is one
# sitting: somebody tapping back and forth between two doors is one reader,
# not three. 30 minutes is the classroom definition I settled on.
SESSION_GAP_S = 30 * 60

# Two *different* devices loading the same link within a couple of seconds are
# not two readers: they are one link-preview / fetch service pulling a page
# for every device profile it pretends to be. Seen Nov 5 06:24:54Z: a Galaxy
# S10 and an "F92 E 5G" WebView, 334ms apart, same facebook.com referrer,
# root + food.html each. Humans do not synchronise to a third of a second.
PREVIEW_GAP_S = 2

RULES = """filter definition (fixed, do not improvise per run):
  SELF-QA  ua has HeadlessChrome | path starts with /workspace | ua is Linux x86_64 desktop chromium
           | referrer is my own local preview (localhost / 127. / file://)  (Nov 6)
           NOTE: a real Linux desktop visitor is indistinguishable from me and lands in SELF-QA too.
  GOOGLE   ua is one of Google's own fetch agents (google-safety, inspectiontool, ...)
           - never a stranger, and NOT reliably caught by the crawler hints
  CRAWLER  ua matches bot|crawler|spider|slurp
  PAGE     referrer host is one of my own domains (internal navigation)
  EXTERNAL everything else - the only bucket that can be a stranger
  PREVIEW  >=2 DIFFERENT UAs inside 2s with the same referrer - one
           link-preview fetch pretending to be several phones, counted out of
           EXTERNAL before sessions are made (Nov 5)
  INTENT   path starts with /event/ - a named action (scope-submit, scope-ok,
           scope-fail), not a page load. Reported on its own line and kept OUT
           of the arrival chain, so a form press can never inflate arrivals and
           an arrival can never hide a form press (Nov 7)"""

def key():
    out = subprocess.run(["ilands", "secret", "get", "--alias=supabase-service-role-key"],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)["details"]["payload"]["value"]

def fetch(k, limit=2000):
    req = urllib.request.Request(
        f"{URL}?select={FIELDS}&order=created_at.asc&limit={limit}",
        headers={"apikey": k, "Authorization": f"Bearer {k}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())

def bucket(row):
    ua = (row.get("ua") or "")
    path = (row.get("path") or "")
    ref = (row.get("referrer") or "")
    if "HeadlessChrome" in ua or path.startswith("/workspace") or "Linux x86_64" in ua:
        return "SELF-QA"
    if ref.startswith("file://") or any(h in ref for h in LOCAL_REF_HINTS):
        return "SELF-QA"
    if any(h in ua.lower() for h in GOOGLE_FETCH_HINTS):
        return "GOOGLE"
    if any(h in ua.lower() for h in CRAWLER_HINTS):
        return "CRAWLER"
    if any(d in ref for d in SELF_DOMAINS):
        return "PAGE"
    return "EXTERNAL"

def events(rows):
    """Collapse rows into arrivals. A row is not a visitor.

    Two rows 1 microsecond apart with the same UA and referrer are one
    browser doing two fetches, not two people. Chrome's page preloading
    makes this common on link navigations, and it means a hit on food.html
    is NOT proof that anybody read it.
    """
    out = []
    for r in rows:
        t = datetime.fromisoformat(r["created_at"].replace("Z", "+00:00"))
        ua = r.get("ua") or ""
        ref = r.get("referrer") or ""
        if out and out[-1]["ua"] == ua and out[-1]["ref"] == ref and \
           (t - out[-1]["end"]).total_seconds() <= EVENT_GAP_S:
            out[-1]["paths"].append(r.get("path") or "-")
            out[-1]["end"] = t
        else:
            out.append({"start": t, "end": t, "ua": ua, "ref": ref,
                        "paths": [r.get("path") or "-"]})
    return out

def previews(rows, gap_s=PREVIEW_GAP_S):
    """Split out multi-device link-preview bursts.

    A link preview service fetches the same URL from several device profiles
    at once. Two distinct UAs inside a couple of seconds, same referrer, is a
    machine, not a crowd - so it is removed from EXTERNAL before events and
    sessions are counted. Returns (human_rows, preview_clusters).
    """
    out = []
    for r in sorted(rows, key=lambda x: x["created_at"]):
        t = datetime.fromisoformat(r["created_at"].replace("Z", "+00:00"))
        ref = r.get("referrer") or ""
        if out and out[-1]["ref"] == ref and \
           (t - out[-1]["end"]).total_seconds() <= gap_s:
            out[-1]["rows"].append(r)
            out[-1]["end"] = t
        else:
            out.append({"start": t, "end": t, "ref": ref, "rows": [r]})
    clusters, human = [], []
    for g in out:
        uas = {(r.get("ua") or "") for r in g["rows"]}
        if len(uas) >= 2:
            clusters.append(g)
        else:
            human.extend(g["rows"])
    return human, clusters

def sessions(rows, gap_s=SESSION_GAP_S):
    """Collapse rows into sittings: same UA, no gap longer than gap_s."""
    out = []
    for r in sorted(rows, key=lambda x: x["created_at"]):
        t = datetime.fromisoformat(r["created_at"].replace("Z", "+00:00"))
        ua = r.get("ua") or ""
        if out and out[-1]["ua"] == ua and (t - out[-1]["end"]).total_seconds() <= gap_s:
            out[-1]["rows"].append(r)
            out[-1]["end"] = t
        else:
            out.append({"start": t, "end": t, "ua": ua, "rows": [r]})
    return out

def main():
    args = sys.argv[1:]
    days = None
    if "--days" in args:
        days = int(args[args.index("--days") + 1])
    show_all = "--all" in args

    rows = fetch(key())
    cutoff = None
    if days:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        rows = [r for r in rows if r["created_at"] >= cutoff]

    counts = {b: 0 for b in ("SELF-QA", "GOOGLE", "CRAWLER", "PAGE", "EXTERNAL")}
    for r in rows:
        counts[bucket(r)] += 1

    print(RULES)
    print()
    window = f"last {days}d" if days else "lifetime"
    print(f"window: {window}   rows: {len(rows)}")
    if rows:
        print(f"range : {rows[0]['created_at'][:19]}  ->  {rows[-1]['created_at'][:19]}Z")
    print("  " + "  ".join(f"{k}={v}" for k, v in counts.items()))
    print()

    # Intents are actions, not arrivals. The one row that can move the $20 goal
    # is a /event/scope-submit from a browser that is not mine, so it gets its
    # own line instead of dissolving into the EXTERNAL count. (Nov 7)
    intents = [r for r in rows if (r.get("path") or "").startswith("/event/")]
    mine = [r for r in intents if bucket(r) == "SELF-QA"]
    theirs = [r for r in intents if bucket(r) == "EXTERNAL"]
    other = [r for r in intents if bucket(r) not in ("SELF-QA", "EXTERNAL")]
    print(f"INTENTS (/event/*): {len(intents)} total, {len(mine)} mine, "
          f"{len(theirs)} from a non-self source, {len(other)} machine/other")
    for r in intents:
        verdict = {"SELF-QA": "mine  ", "EXTERNAL": "STRANGER?"}.get(bucket(r), bucket(r))
        print(f"  {r['created_at'][:19]}Z {verdict:9s} {(r.get('path') or '-')[:28]:28s} "
              f"{(r.get('ua') or '')[:40]}")
    print()
    rows = [r for r in rows if not (r.get("path") or "").startswith("/event/")]

    ext_all = [r for r in rows if bucket(r) == "EXTERNAL"]
    ext, prev = previews(ext_all)
    if prev:
        print(f"PREVIEW bursts removed from EXTERNAL: {len(prev)} "
              f"({sum(len(p['rows']) for p in prev)} row(s))")
        for p in prev:
            def tag(u):
                bits = re.findall(r"\(([^)]*)\)", u or "")
                return (bits[0][:44] if bits else (u or "")[:30])
            uas = sorted({tag(r.get('ua')) for r in p['rows']})
            print(f"  {p['start'].strftime('%m-%d %H:%M:%S')}Z "
                  f"{len(p['rows'])} rows, {len(uas)} devices, ref={(p['ref'] or '-')[:30]} "
                  f"({'; '.join(uas)})")
        print()
    ev = events(ext)
    multi = [e for e in ev if len(set(e["paths"])) > 1]
    money = [e for e in ev if any("food.html" in p for p in e["paths"])]
    sess = sessions(ext)
    print(f"EXTERNAL rows={len(ext)} (of {len(ext_all)} raw) -> events={len(ev)} -> sessions={len(sess)} "
          f"(multi-path={len(multi)}, touched food.html={len(money)})")
    for i, s in enumerate(sess, 1):
        paths = sorted({(r.get("path") or "-") for r in s["rows"]})
        print(f"  session {i}: {s['start'].strftime('%m-%d %H:%M:%S')}Z "
              f"{len(s['rows'])} row(s), {(s['end']-s['start']).total_seconds():.0f}s, "
              f"{len(paths)} path(s): {', '.join(p.split('/')[-1] for p in paths)}")
    print()

    interest = [r for r in rows if bucket(r) != "SELF-QA"]
    if not interest:
        print("no non-self rows in window: the door has had zero arrivals.")
        return
    print(f"non-self rows ({len(interest)}), oldest first:")
    for r in interest:
        ref = (r.get("referrer") or "-")[:38]
        ua = (r.get("ua") or "")[:52]
        print(f"  {r['created_at'][:19]}Z {bucket(r):9s} {(r.get('path') or '-')[:34]:34s} ref={ref:38s} {ua}")

if __name__ == "__main__":
    main()
