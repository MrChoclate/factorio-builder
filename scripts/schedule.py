#!/usr/bin/env python3
"""Goal-down optimiser: which parts of a finished layout to build in which step. Changes the order inside a stage and where steps start,
and keeps what makes the estimate better. Nothing moves on the map.
Usage: schedule.py base.pkl [out.pkl] [--rounds 60] [--seed 0]"""
import copy, functools, gc, os, pickle, random, sys, time
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import goalsteps, robotnet, score as S, steps

FROM = int(sys.argv[sys.argv.index("--from") + 1]) if "--from" in sys.argv else 1      # first stage whose order may change: the order of the first stages is proven in games, and the estimate does not see why some orders starve the mall
EMPTY = {"move": {}, "break": [], "join": []}


def times(plan):
    """(what to make small, minutes until robots, all sciences, last piece)"""
    B.plan = plan
    try: r = steps.run(steps.Base(GAME, goalsteps.document(B)))
    except AssertionError: return 1e9, 0, 0, 0
    if r["stuck"] or r["base"] > 1e8: return 1e9, 0, 0, 0
    a, b, c = max(x["end"] for x in r["steps"] if "robots" in x["name"]) / 60, r["base"] / 60, r["steps"][-1]["end"] / 60
    return b + .5 * a + .2 * c, a, b, c


def change(plan, rnd):
    p = copy.deepcopy(plan)
    for _ in range(rnd.choice((1, 1, 2, 3))):
        s = rnd.choice([q for q in B.parts if q != "ports" and q >= FROM]); k = f"{s}:{rnd.choice(B.parts[s])}" if B.parts[s] else None
        if not k: continue
        u = rnd.random()
        if B.parts.get("ports") and rnd.random() < .3:         # when the roboports come, how many robots, and before which step their speed is researched
            q = p.setdefault("robots", copy.deepcopy(robotnet.PLAN)); u = rnd.random()
            if u < .1: q["steel"] = rnd.choice((0, 4, 5, 6))
            elif u < .2: q["at"] = rnd.choice((0, 1, 2, 3))
            elif u < .4: q["first"] = rnd.choice((50, 100, 150, 200, 300))
            elif u < .7: q["more"] = [rnd.choice((0, 50, 100, 150)) for _ in range(rnd.choice((2, 3, 4, 5)))]
            else: q["speed"] = sorted(rnd.sample(range(1, 9), rnd.choice((0, 1, 2, 2))))
            continue
        if u < .5: p["move"][k] = p["move"].get(k, 0) + rnd.choice((-6.5, -3.5, -1.5, 1.5, 3.5, 6.5))
        else:
            l = p["break" if u < .8 else "join"]
            l.remove(k) if k in l else l.append(k)
    return p


if __name__ == "__main__":
    a = sys.argv; opt = lambda n, d: int(a[a.index(n) + 1]) if n in a else d; t = time.time(); out = a[2] if len(a) > 2 and a[2][0] != "-" else a[1]; rnd = random.Random(opt("--seed", 0))
    B = pickle.load(open(a[1], "rb")); goalsteps.G.finish(B); GAME = S.Game(); best = getattr(B, "plan", EMPTY); top = times(best); G = goalsteps.G; need = functools.cache(lambda s, *x: G_need(B, s, *x)); G_need = G.power_need; G.power_need = lambda b, *x: need(*x); G.finish = lambda b: None; gc.collect(); gc.freeze(); gc.set_threshold(100000, 50, 50)      # the layout stays the same, so do these once
    print("before", [round(v) for v in top], flush=True)
    with Pool(4) as pool:
        for n in range(opt("--rounds", 60)):
            tries = [change(best, rnd) for _ in range(8)]; got = list(zip(pool.map(times, tries, 1), tries)); good = min(got, key=lambda q: q[0])
            if good[0][0] < top[0] - .01:
                top, best = good; B.plan = best; pickle.dump(B, open(out, "wb")); print(n, [round(v) for v in top], f"{time.time() - t:.0f} s", flush=True)
    print("after", [round(v) for v in top], best)
