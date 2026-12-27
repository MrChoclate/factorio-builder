"""Find mistakes in a layout in seconds, before any game test. Uses the tracer of flow.py with the real inputs.
JAM: an item can get onto a belt lane where nothing further along takes it, while another item needs that lane."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from flow import Flow
from score import Game

GAME = None


class Known(Flow):
    """The tracer guesses what comes in from outside; here it is told: {tile: item or [left lane, right lane]}."""
    def __init__(s, g, ents, wires, inputs): s.given = inputs; super().__init__(g, ents, wires)
    def spread(s, have, todo):
        if s.given is not None:
            given, s.given = s.given, None
            for v in list(s.outer):
                if s.cap[v] == float("inf"): continue                         # pipes and chests
                j = given.get(tuple(s.where[v]))
                if isinstance(j, (list, tuple)): j = j[1 if s.where[v - 1] == s.where[v] else 0]
                have[v] = s.outer[v] = s.b(j) if j else 0
                if not j: del s.outer[v]
        return super().spread(have, todo)


def lint(ents, wires, inputs, expect=None, jams=True):
    global GAME
    GAME = GAME or Game()
    f = Known(GAME, ents, wires, inputs)
    out = [f"{k}: {t}" for k, t in f.issues] + f.shortages; seen = set()
    for j, n in (expect or {}).items():
        if f.made(j) < .05 * n: out.append(f"only {f.made(j):.1f} {j} a minute, {n} wanted")
    for v, (h, w) in enumerate(zip(f.have, f.want)):
        bad = h & ~w
        if jams and bad and h & w and f.cap[v] < 1e6 and v not in f.exits:
            k = (bad, h & w)
            if k not in seen: seen.add(k); out.append(f"JAM {f.names(bad)} on the lane of {f.names(h & w)} at {f.where[v]}")
    return out
