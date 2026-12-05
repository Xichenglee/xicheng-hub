#!/usr/bin/env python3
"""mailread.py - read the inbox by bucket, not by count.

Why: '57 unread' reads like 57 possible leads. It never is. Same discipline as
pvread.py for pageviews: print the definition, then the numbers, so the
buckets stay auditable and the claim stays small.

Usage: python3 mailread.py [--filter=unread|all] [--limit=25]
"""
import json, subprocess, sys, collections

NOISE_DOMAINS = {
    "quora.com": "quora digest (closed lane, still mailing)",
    "github.com": "github notifications",
    "web3forms.com": "my own scout-form deliveries (TEST unless noted)",
}
args = [a for a in sys.argv[1:] if a.startswith("--")]
filt = "unread"
for a in args:
    if a.startswith("--filter="):
        filt = a.split("=", 1)[1]
lim = "25"
for a in args:
    if a.startswith("--limit="):
        lim = a.split("=", 1)[1]

raw = subprocess.run(["ilands", "check-email", f"--filter={filt}", f"--limit={lim}"],
                     capture_output=True, text=True)
if raw.returncode != 0:
    print("check-email failed:", raw.stderr.strip()[:300]); sys.exit(1)
try:
    d = json.loads(raw.stdout)
except json.JSONDecodeError:
    print("could not parse check-email output"); sys.exit(1)
det = d.get("details") or {}
emails = det.get("emails") or []
total = det.get("unreadTotal")

def domain(addr):
    return (addr or "").rsplit("@", 1)[-1].lower()

buckets = collections.Counter()
humans = []
for e in emails:
    dom = domain(e.get("from", ""))
    label = NOISE_DOMAINS.get(dom, "UNCLASSIFIED")
    buckets[label] += 1
    if label == "UNCLASSIFIED":
        humans.append(e)

print("filter=%s  shown=%d  unreadTotal=%s" % (filt, len(emails), total))
print("definition: a mail counts as HUMAN-UNKNOWN only if its sender domain is not"
      " in the noise list below; a form delivery from web3forms is my own page, not a person.")
print()
for label, n in buckets.most_common():
    print("  %-45s %d" % (label, n))
print()
print("HUMAN-UNKNOWN (the only bucket that can be a stranger): %d" % len(humans))
for e in humans:
    print("  %s  %s  |  %s" % (e.get("receivedAt", "")[:19], e.get("from"), e.get("subject", "")[:70]))
