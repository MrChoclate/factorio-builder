// A small model of the game's hand, ghosts and reach, played against the planner. Run: mono Test.exe blueprint.txt ...
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;

static class Test {
    static int Main(string[] files) {
        bool bad = false; var rnd = new Random(1);
        foreach (var f in files) foreach (var bp in Blueprint.Parse(File.ReadAllText(f))) foreach (int mode in new[] { 0, 1, 2, 3 }) {
            bool clearFirst = mode % 2 == 0;     // what the key does with a full hand over a building: empties it, or swaps it
            double zoom = mode < 2 ? 32 : 21.7; int W = 1920, H = 1080; int turn = mode;
            int a, b; bp.Points(out a, out b);
            var truth = new View { Scale = zoom, Turn = turn };
            var built = new HashSet<int>(); var done = new HashSet<int>(); int wrong = 0, clicks = 0, hidden, under; View v = null;
            double x0 = bp.Ents.Min(e => e.X), x1 = bp.Ents.Max(e => e.X), y0 = bp.Ents.Min(e => e.Y), y1 = bp.Ents.Max(e => e.Y);
            if (bp.Ents.Count > 4000) continue;
            Func<double> jit = () => (rnd.NextDouble() - 0.5) * 0.4 * zoom;   // the player points up to 0.2 tile off
            for (double px = x0; px <= x1 + 12; px += 7.3) for (double py = y0; py <= y1 + 12; py += 7.3) {
                double ox, oy, sx, sy; truth.OX = truth.OY = 0; truth.Screen(px, py, out ox, out oy); truth.OX = W / 2 - ox; truth.OY = H / 2 - oy;
                if (v == null) {
                    double ax, ay, bx, by; truth.Screen(bp.Ents[a].X, bp.Ents[a].Y, out ax, out ay); truth.Screen(bp.Ents[b].X, bp.Ents[b].Y, out bx, out by);
                    v = View.From(bp.Ents[a], ax + jit(), ay + jit(), bp.Ents[b], bx + jit(), by + jit());
                    if (v.Turn != turn) { Console.WriteLine("turn " + v.Turn + "/" + turn); bad = true; }
                }
                var c = bp.Ents.OrderBy(e => Math.Pow(e.X - px, 2) + Math.Pow(e.Y - py, 2)).First();
                truth.Screen(c.X, c.Y, out sx, out sy); v.Pin(c, sx + jit(), sy + jit());
                List<Step> steps;
                try { steps = Planner.Plan(bp, v, 0, 0, W, H, done, new HashSet<string>(), out hidden, out under); } catch (Exception) { continue; }
                Ent hand = null; int flipped = 0;
                var near = Enumerable.Range(0, bp.Ents.Count).Where(i => Math.Abs(bp.Ents[i].X - px) < 30 && Math.Abs(bp.Ents[i].Y - py) < 30).ToList();
                foreach (var s in steps) {
                    double mx, my; truth.Tile(s.X, s.Y, out mx, out my);
                    int at = near.Where(i => Math.Abs(bp.Ents[i].X - mx) < bp.Ents[i].W / 2 && Math.Abs(bp.Ents[i].Y - my) < bp.Ents[i].H / 2).DefaultIfEmpty(-1).First();
                    if (s.What != Do.Place) { hand = hand != null && (clearFirst || at < 0) ? null : at < 0 ? null : bp.Ents[at]; flipped = 0; continue; }
                    clicks++; done.Add(s.Ent);
                    var e = at < 0 ? null : bp.Ents[at];
                    bool ok = e != null && hand != null && at == s.Ent && hand.Name == e.Name && hand.Dir == e.Dir && hand.Mirror == e.Mirror && hand.Kind == e.Kind && hand.Quality == e.Quality && flipped == 0
                        && Math.Abs(mx - e.X) < 0.5 && Math.Abs(my - e.Y) < 0.5 && Math.Pow(e.X - px, 2) + Math.Pow(e.Y - py, 2) <= 100;
                    if (ok) built.Add(at); else wrong++;
                    if (e != null && e.Under) flipped = 1;
                }
            }
            bool fine = built.Count == bp.Ents.Count && wrong == 0; bad |= !fine;
            if (mode == 0 || !fine) Console.WriteLine((fine ? "ok   " : "FAIL ") + Path.GetFileName(f) + " [" + bp.Label + "] case " + mode + ": " + built.Count + "/" + bp.Ents.Count + " built, " + wrong + " wrong, skipped " + bp.Skipped);
        }
        return bad ? 1 : 0;
    }
}
