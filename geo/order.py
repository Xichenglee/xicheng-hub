#!/usr/bin/env python3
"""order.py - what order should the stops go in? (class 82, Nov 15)

route.py measures a plan I already wrote. It cannot tell me whether that plan is
the short one, because the order came out of my head. This solves the order.

  order.py <dir-of-pulls> --anchor LAT,LNG --stops "a,b,c,d" [--first NAME] [--last NAME]

Exact search over every permutation (fine to 8 stops). Cost is
haversine * DETOUR / WALK_M_PER_MIN, i.e. the same street model route.py prints,
so a number here and a number there are the same number.

Two things it deliberately does NOT know:
  - opening hours. A kissaten that serves a morning set is not a lunch stop, so
    --first / --last exist to pin what the clock pins, not what the map wants.
  - category balance. If you ask for two coffees it will happily put them next to
    each other because that is the shorter walk.
"""
import argparse, itertools, sys
from route import load, find, haversine, DETOUR, WALK_M_PER_MIN


def matrix(points):
    return [[haversine(a, b) * DETOUR for b in points] for a in points]


def legs(points):
    return [list(points[i:i + 2]) for i in range(len(points) - 1)]


def cost(order_idx, m, arow):
    total = arow[order_idx[0]]
    for u, v in zip(order_idx, order_idx[1:]):
        total += m[u][v]
    return total


def solve(n, m, arow, first=None, last=None):
    idx = list(range(n))
    pinned_mid = [i for i in idx if i not in (first, last)]
    best = None
    for perm in itertools.permutations(pinned_mid):
        order = []
        if first is not None:
            order.append(first)
        order.extend(perm)
        if last is not None:
            order.append(last)
        total = cost(order, m, arow)
        if best is None or total < best[0]:
            best = (total, order)
    return best


def show(label, order, names, m, arow):
    total = cost(order, m, arow)
    print(f"\n{label}")
    print(f"  {'#':>2}  {'stop':40} {'leg':>9} {'min':>6} {'walked':>8}")
    prev = None
    walked = 0.0
    for k, i in enumerate(order, 1):
        leg = arow[i] if prev is None else m[prev][i]
        walked += leg
        print(f"  {k:>2}  {names[i][:40]:40} {leg:>7.0f} m {leg / WALK_M_PER_MIN:>5.1f} {walked:>6.0f} m")
        prev = i
    print(f"  total {total:.0f} m on foot / {total / WALK_M_PER_MIN:.1f} min")
    return total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("directory")
    ap.add_argument("--anchor", required=True, help="LAT,LNG (station door, hotel, anywhere)")
    ap.add_argument("--stops", required=True, help="comma separated, unordered")
    ap.add_argument("--first")
    ap.add_argument("--last")
    ap.add_argument("--mine", help="my hand-picked order, '>' separated, to compare against")
    args = ap.parse_args()

    anchor = tuple(float(x) for x in args.anchor.split(","))
    places = load(args.directory)
    stops = [find(places, s.strip()) for s in args.stops.split(",")]
    names = [s["name"] for s in stops]
    if len(stops) > 8:
        sys.exit(f"{len(stops)} stops is past the exact-search range; trim or split the day")

    pts = [(s["lat"], s["lng"]) for s in stops]
    m = matrix(pts)
    arow = [haversine(anchor, p) * DETOUR for p in pts]

    first = names.index(find(places, args.first)["name"]) if args.first else None
    last = names.index(find(places, args.last)["name"]) if args.last else None
    if first is not None and last is not None and first == last:
        sys.exit("--first and --last name the same stop")

    print(f"anchor {anchor[0]:.6f},{anchor[1]:.6f}   {len(stops)} stops   detour x{DETOUR}   "
          f"pace {WALK_M_PER_MIN:.0f} m/min")

    best_total, best_order = solve(len(stops), m, arow, first, last)
    if args.mine:
        mine_names = [find(places, s.strip())["name"] for s in args.mine.split(">")]
        if sorted(mine_names) != sorted(names):
            sys.exit(f"--mine has different stops than --stops:\n  mine {sorted(mine_names)}\n  stops {sorted(names)}")
        mine_order = [names.index(n) for n in mine_names]
        mine_total = show("my hand-picked order", mine_order, names, m, arow)
        show("shortest order", best_order, names, m, arow)
        delta = mine_total - best_total
        words = (f"costs {delta:.0f} m / {delta / WALK_M_PER_MIN:.1f} min more than the shortest"
                 if delta > 0 else "is already the shortest")
        print(f"\nverdict: my order {words}")
        if delta > 0:
            print("  shortest:", " -> ".join(names[i] for i in best_order))
    else:
        show("shortest order", best_order, names, m, arow)


if __name__ == "__main__":
    main()