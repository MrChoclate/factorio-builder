"""Goal-down optimiser, step 5: try many layouts of the whole base, with the real score. Bounded by the number of layouts, repeatable.
Usage: goalsearch.py OUT_FOLDER [--first 0] [--n 64] [--jobs 4]"""
import json, os, pickle, random, sys, time
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import goalbase as G, score as S
from goalbase import encode


def settings(seed):
    rnd = random.Random(seed)
    return dict(seed=seed, steps=rnd.choice((3000, 6000)), cols=rnd.choice((2, 3, 3, 4)), gap=rnd.choice((4, 5, 6, 7)), corr=rnd.choice((12, 14, 16, 18)), late=rnd.choice((3, 4)))


def run(seed):
    s = settings(seed); t = time.time(); row = dict(s, score=None)
    try:
        b = G.build_base(LIB, log=lambda *a: None, **s); row["cost"] = round(b.cost)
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
    with Pool(opt("--jobs", 4)) as p, open(os.path.join(OUT, "log.jsonl"), "a") as log:
        for r in p.imap_unordered(run, range(opt("--first", 0), opt("--first", 0) + opt("--n", 64))):
            log.write(json.dumps(r) + "\n"); log.flush()
    print("search", round(time.time() - t), "s")
