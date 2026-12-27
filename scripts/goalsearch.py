"""Goal-down optimiser, step 5: try many layouts of the whole base, with the real score. Bounded by the number of layouts, repeatable.
First --n fresh layouts, then --rounds rounds that change the best eight a little.
Usage: goalsearch.py OUT_FOLDER [--first 0] [--n 64] [--rounds 0] [--jobs 4]"""
import json, os, pickle, random, sys, time
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import goalbase as G, score as S
from goalbase import encode


def settings(seed):
    rnd = random.Random(seed)
    return dict(seed=seed, steps=rnd.choice((6000, 15000)), cols=rnd.choice((2, 3, 4)), gap=rnd.choice((4, 5, 6, 7)), corr=rnd.choice((12, 14, 16, 18)), late=99, walk=rnd.choice((.7, 1, 1.5, 2)))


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
            st = G.finish(b); r, _ = G.rate_base(GAME, b, st); row.update(score=r["score"], pieces=len(st[-1].ents), faults=len(r["connections"]))
            if r["score"] < float("inf"): pickle.dump(b, open(os.path.join(OUT, f"{seed}.pkl"), "wb")); [open(os.path.join(OUT, f"{seed}-{i + 1}.txt"), "w").write(encode(x.obj()) + "\n") for i, x in enumerate(st)]
            else: row["score"], row["why"] = None, "not at 60: " + str(r["connections"])[:300]
    except Exception as e: row["why"] = repr(e)[:120]
    row["seconds"] = round(time.time() - t, 1); return row


if __name__ == "__main__":
    a = sys.argv; opt = lambda n, d: int(a[a.index(n) + 1]) if n in a else d
    OUT = a[1]; os.makedirs(OUT, exist_ok=True); LIB = G.library(); GAME = S.Game(); t = time.time()
    n, first = opt("--n", 64), opt("--first", 0); rows = []
    with Pool(opt("--jobs", 4)) as p, open(os.path.join(OUT, "log.jsonl"), "a") as log:
        for k in range(1 + opt("--rounds", 0)):
            best = sorted((r for r in rows if r["score"]), key=lambda r: r["score"])[:8]; ids = range(first + k * n, first + k * n + n)
            for r in p.imap_unordered(run, [change(i, best[i % len(best)]) for i in ids] if k else ids):
                rows.append(r); log.write(json.dumps(r) + "\n"); log.flush()
            print(f"round {k}: best {min([r['score'] for r in rows if r['score']], default=0) / 60:.1f} min after {time.time() - t:.0f} s", flush=True)
    print("search", round(time.time() - t), "s")
