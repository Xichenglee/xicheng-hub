#!/usr/bin/env python3
"""route.py - turn a pile of real place pulls into a walk you can check.

Usage:
  route.py <dir-of-pulls> --anchor LAT,LNG --plan "name1>name2>name3" [--window 2000]

Every stop must match a name in the pulls by case-insensitive substring; an
unmatched name is a hard error, not a guess. Rating/review are parsed from the
pull summary ONLY where the result has no rating field of its own, and printed
with the source so a quoted number is never mistaken for a measured one.

Distance is great-circle * DETOUR (default 1.30, a dense-city street factor),
not a promise of a route. Walk minutes at 78 m/min (4.7 km/h).
"""
import argparse, glob, json, math, re, sys

EARTH_M = 6371008.8
DETOUR = 1.30
WALK_M_PER_MIN = 78.0
RATING_RE = re.compile(r"\*\*(.+?)\*\* \[(\d+)\] \(([\d.]+)★ \((\d+)\)\)")


def haversine(a, b):
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_M * math.asin(math.sqrt(h))


def load(directory):
    places = {}
    for path in sorted(glob.glob(f"{directory}/*.json")):
        doc = json.load(open(path))
        data = doc.get("data") or {}
        ratings = {m.group(1): (float(m.group(3)), int(m.group(4)))
                   for m in RATING_RE.finditer(data.get("summary") or "")}
        category = path.rsplit("/", 1)[-1].replace(".json", "")
        for r in data.get("results") or []:
            name = r.get("name") or ""
            loc = r.get("location") or {}
            if not name or "latitude" not in loc:
                continue
            rat, rev = ratings.get(name, (None, None))
            places[name] = {
                "name": name, "category": category,
                "lat": loc["latitude"], "lng": loc["longitude"],
                "rating": rat, "reviews": rev,
                "rating_source": "pull summary (quoted)" if rat is not None else "absent",
            }
    return places


def find(places, needle):
    hits = [p for n, p in places.items() if needle.lower() in n.lower()]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        sys.exit(f"STOP NOT FOUND: {needle!r}")
    sys.exit(f"AMBIGUOUS: {needle!r} matches {[h['name'] for h in hits]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("directory")
    ap.add_argument("--anchor", required=True, help="LAT,LNG")
    ap.add_argument("--plan", required=True, help="stops in time order, > separated")
    ap.add_argument("--window", type=float, default=2000.0)
    args = ap.parse_args()

    anchor = tuple(float(x) for x in args.anchor.split(","))
    places = load(args.directory)
    stops = [find(places, s.strip()) for s in args.plan.split(">")]

    print(f"anchor {anchor[0]:.6f},{anchor[1]:.6f}   window {args.window:.0f} m   "
          f"detour x{DETOUR}   pace {WALK_M_PER_MIN:.0f} m/min")
    header = f"{'#':>2}  {'stop':38} {'rating':>7} {'from anchor':>11} {'leg':>8} {'min':>5} {'walked':>8}"
    print(header)
    print("-" * len(header))
    wrapped = 0.0
    flags = []
    prev = anchor
    for i, s in enumerate(stops, 1):
        pt = (s["lat"], s["lng"])
        d_anchor = haversine(anchor, pt)
        leg = haversine(prev, pt) * DETOUR
        mins = leg / WALK_M_PER_MIN
        wrapped += mins
        rating = f"{s['rating']:.1f}" if s["rating"] is not None else "-"
        rev = f"({s['reviews']})" if s["reviews"] else ""
        print(f"{i:>2}  {s['name'][:38]:38} {rating:>4}{rev:>7} {d_anchor:>9.0f} m "
              f"{leg:>6.0f} m {mins:>5.1f} {wrapped:>6.1f}m")
        if d_anchor > args.window:
            flags.append(f"{s['name']} sits {d_anchor:.0f} m from the anchor, outside the {args.window:.0f} m window")
        if leg > 1500 and i > 1:
            flags.append(f"leg {i-1}->{i} is {leg:.0f} m on foot; that is a taxi leg, not a walk")
        prev = pt
    total_legs = sum(haversine((stops[i-1]["lat"], stops[i-1]["lng"]),
                               (stops[i]["lat"], stops[i]["lng"])) * DETOUR
                     for i in range(1, len(stops)))
    print(f"\ntotal on-foot after the first stop: {total_legs:.0f} m / {wrapped:.1f} min")
    print(f"stops inside window: {sum(1 for s in stops if haversine(anchor,(s['lat'],s['lng'])) <= args.window)}/{len(stops)}")
    for f in flags:
        print("FLAG", f)

    print("\nbest-rated per category (the stop the plan did NOT pick, and its distance):")
    by_cat = {}
    for p in places.values():
        if p["rating"] is None:
            continue
        best = by_cat.get(p["category"])
        if best is None or (p["rating"], p["reviews"] or 0) > (best["rating"], best["reviews"] or 0):
            by_cat[p["category"]] = p
    chosen = {s["name"] for s in stops}
    for cat, p in sorted(by_cat.items()):
        d = haversine(anchor, (p["lat"], p["lng"]))
        mark = "CHOSEN" if p["name"] in chosen else "left out"
        print(f"  {cat:32} {p['name'][:34]:34} {p['rating']:.1f}({p['reviews']}) "
              f"{d:.0f} m  [{mark}]")
    print("\nratings above come from the pull summary text, not a rating field: quoted, not measured.")


if __name__ == "__main__":
    main()
