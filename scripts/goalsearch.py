"""Goal-down optimiser, step 5: try many layouts of the whole base, with the score of its building steps. Bounded by the number of layouts, repeatable.
First --n fresh layouts, then --rounds rounds that change the best eight a little.
Usage: goalsearch.py OUT_FOLDER [--first 0] [--n 64] [--rounds 0] [--jobs 4] [--late STAGE] [--from LOG]     --from: go on from the layouts of an earlier search"""
import json, os, pickle, random, sys, time
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import goalbase as G, goalsteps, score as S, steps
from goalbase import encode


def settings(seed):
    rnd = random.Random(seed)
    return dict(seed=seed, steps=rnd.choice((10000, 20000)), cols=rnd.choice((2, 2, 3)), gap=rnd.choice((4, 5, 6, 7)), corr=rnd.choice((12, 14, 16, 18)), late=LATE or rnd.choice((5, 6, 8, 99)), walk=rnd.choice((.7, 1, 1.5, 2)))


def change(seed, row):
    """Settings for a small change of a finished layout."""
    rnd = random.Random(seed); s = {k: row[k] for k in ("cols", "gap", "corr", "late", "walk")}
    s["gap"] = max(3, s["gap"] + rnd.choice((-1, 0, 0, 1))); s["corr"] = max(9, s["corr"] + rnd.choice((-2, -1, 0, 0, 1))); s["walk"] = round(s["walk"] * rnd.choice((.7, 1, 1, 1.4)), 2)
    return dict(s, seed=seed, steps=rnd.choice((20, 100, 400, 1500)), start=row["columns"])


def run(s):
    s = settings(s) if isinstance(s, int) else s; seed = s["seed"]; t = time.time(); row = dict(s, score=None)
    G.layout.WALK = s.pop("walk")
    try:
        b = G.build_base(LIB, log=lambda *a: None, **s); row.update(cost=round(b.cost), columns=b.columns)
        if b.bad: row["why"] = "belts: " + str(b.bad)[:80]
        else:
            r = steps.run(steps.Base(GAME, goalsteps.document(b))); row.update(score=r["score"] if not r["stuck"] else None, silo=r["silo"], why=r["stuck"], pieces=len(b.ents), spent={k: round(v / 60) for k, v in r["spent"].items()})
            if not r["stuck"] and r["score"] < float("inf"): pickle.dump(b, open(os.path.join(OUT, f"{seed}.pkl"), "wb"))
            else: row["score"], row["why"] = None, row["why"] or "not at 60: " + str(r["missing"])[:300]
    except Exception as e: row["why"] = repr(e)[:120]
    row["seconds"] = round(time.time() - t, 1); return row


if __name__ == "__main__":
    a = sys.argv; opt = lambda n, d: int(a[a.index(n) + 1]) if n in a else d
    LATE = opt("--late", 0); OUT = a[1]; os.makedirs(OUT, exist_ok=True); LIB = G.library(); GAME = S.Game(); t = time.time()
    n, first = opt("--n", 64), opt("--first", 0); rows = [json.loads(l) for l in open(a[a.index("--from") + 1])] if "--from" in a else []; old = rows
    with Pool(opt("--jobs", 4)) as p, open(os.path.join(OUT, "log.jsonl"), "a") as log:
        for k in range(bool(old), 1 + opt("--rounds", 0)):
            best = sorted((r for r in rows if r["score"]), key=lambda r: r["score"])[:8]; ids = range(first + k * n, first + k * n + n)
            for r in p.imap_unordered(run, [change(i, best[i % len(best)]) for i in ids] if k else ids):
                rows.append(r); log.write(json.dumps(r) + "\n"); log.flush()
            print(f"round {k}: best {min([r['score'] for r in rows if r['score']], default=0) / 60:.1f} min after {time.time() - t:.0f} s", flush=True)
    print("search", round(time.time() - t), "s")
