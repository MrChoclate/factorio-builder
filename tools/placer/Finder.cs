// Finds ghosts on the screen by their blue tint and builds them, with no blueprint string and no aiming.
// It talks to the game only through IGame, so Test2.cs can play it against a model of the game.
using System;
using System.Collections.Generic;
using System.Linq;

public class Pic { public int X, Y, W, H; public int[] P; public int At(int x, int y) { return P[(y - Y) * W + x - X]; } }

public interface IGame {
    int W { get; } int H { get; }
    Pic Grab(int x, int y, int w, int h);   // the picture of this part of the game, clipped to it
    void Move(int x, int y); void Key(); void Click(); void Escape(); void Wait(int ms);
    void Say(string s); long Now { get; }   // ms
}
public class StopException : Exception { public StopException(string s) : base(s) { } }

public class Template { public int W, H, Fails; public int[] P, Hover, Hand;   // Hover and Hand: how it looks under the mouse with an empty hand, and with its item in the hand
    public bool Missing; }

public class Finder {
    readonly IGame g; readonly int d, cx, cy; readonly List<Template> known;
    int look = 200; bool timed;   // how long the screen needs to show what the mouse did; measured on the first ghost
    public int Lag { get { return look; } }
    readonly HashSet<int> under = new HashSet<int>();
    public int Built, Measured; public int NoItem;
    class Box { public int X, Y, W, H; public Template T; public double Cx { get { return X + W / 2.0; } } public double Cy { get { return Y + H / 2.0; } } }
    Box last; double farthest; int badRow; bool outOfReach;

    public Finder(IGame game, int delay, List<Template> templates) { g = game; d = Math.Max(34, delay);   // at least two frames of the game between any two things it has to notice
        known = templates; cx = g.W / 2; cy = g.H / 2; }

    // Ghosts are drawn through a blue filter that takes most of the red away.
    public static bool Blue(int p) { int r = p >> 16 & 255, q = p >> 8 & 255, b = p & 255; return b > r * 1.25 + 12 && q > r * 1.1 + 6 && b > 45; }
    static int Diff(int a, int b) { return Math.Max(Math.Abs((a >> 16 & 255) - (b >> 16 & 255)), Math.Max(Math.Abs((a >> 8 & 255) - (b >> 8 & 255)), Math.Abs((a & 255) - (b & 255)))); }

    public static int[] Sums(Pic p) {
        int w = p.W + 1; var s = new int[w * (p.H + 1)];
        for (int y = 0; y < p.H; y++) { int row = 0; for (int x = 0; x < p.W; x++) { if (Blue(p.P[y * p.W + x])) row++; s[(y + 1) * w + x + 1] = s[y * w + x + 1] + row; } }
        return s;
    }
    static double Density(Pic p, int[] s, int x, int y, int r) {
        int x0 = Math.Max(0, x - p.X - r), y0 = Math.Max(0, y - p.Y - r), x1 = Math.Min(p.W, x - p.X + r + 1), y1 = Math.Min(p.H, y - p.Y + r + 1), w = p.W + 1;
        return x1 <= x0 || y1 <= y0 ? 0 : (s[y1 * w + x1] - s[y0 * w + x1] - s[y1 * w + x0] + s[y0 * w + x0]) / (double)((x1 - x0) * (y1 - y0));
    }
    bool Covered(double x, double y) { return x < 4 || y < 4 || x > g.W - 4 || y > g.H - 4 || (y > g.H * 0.88 && Math.Abs(x - cx) < g.W * 0.33) || (x > g.W * 0.85 && y < g.H * 0.33); }

    // Empties the hand over the character, where there is nothing to pick up, and looks at what the last click did.
    void Clear() { g.Move(sx, sy); g.Wait(d); g.Key(); g.Wait(d); }
    int sx, sy, windows;
    // Looks for a spot where the key only empties the hand. On ore, water, concrete and so on it picks something up, and the next press would drop it again.
    bool Spot() {
        int a = Math.Max(24, g.H / 16);
        foreach (var o in new[] { new[] { 0, 0 }, new[] { 0, 1 }, new[] { 0, -1 }, new[] { 1, 0 }, new[] { -1, 0 }, new[] { 2, 2 }, new[] { -2, 2 }, new[] { 2, -2 }, new[] { -2, -2 }, new[] { 4, 0 }, new[] { -4, 0 }, new[] { 0, 4 }, new[] { 0, -4 } }) {
            sx = cx + o[0] * a; sy = cy + o[1] * a; g.Move(sx, sy); g.Wait(look); var p = g.Grab(sx - 8, sy - 8, 17, 17);
            if (Density(p, Sums(p), sx, sy, 8) > 0.05) continue;
            Clear(); g.Wait(look); var one = g.Grab(sx - a, sy - a, 2 * a, 2 * a); g.Key(); g.Wait(look); var two = g.Grab(sx - a, sy - a, 2 * a, 2 * a); g.Key(); g.Wait(look); var three = g.Grab(sx - a, sy - a, 2 * a, 2 * a);
            int ab = Changed(one, two, 30), ac = Changed(one, three, 30);
            if (ab < 40 || ab < 2 * ac) return true;   // nothing comes and goes with the key
        }
        return false;
    }
    // A click with an empty hand opens the building's window. Close it again.
    static double Grey(Pic p) { int n = 0; foreach (int v in p.P) { int r = v >> 16 & 255, q = v >> 8 & 255, b = v & 255; if (r > 28 && r < 72 && Math.Abs(r - q) < 4 && Math.Abs(r - b) < 4) n++; } return n / (double)p.P.Length; }
    bool Window() { var p = g.Grab(cx - 150, cy - 100, 300, 200); return Grey(p) > Grey(Part(p)) + 0.3; }
    void Check() {
        if (last == null) return;
        var b = last; last = null; var now = g.Grab(b.X, b.Y, b.W, b.H);
        double size = Tile(), dist = Math.Sqrt((b.Cx - cx) * (b.Cx - cx) + (b.Cy - cy) * (b.Cy - cy));
        if (Changed(Part(now), now, 30) > 0.15 * now.W * now.H) { Built++; b.T.Fails = 0; farthest = Math.Max(farthest, dist); badRow = 0; }
        else {
            if (Window()) { g.Escape(); g.Wait(look); b.T.Missing = true; if (++windows >= 2) throw new StopException("Stopped: clicks open windows instead of building. Check the pipette key, and that you carry the buildings."); }
            b.T.Fails++; int f; tried.TryGetValue(Place(b, 0), out f); tried[Place(b, 0)] = f + (size > 0 && dist > 9.5 * size ? 2 : 1);
            if (dist > farthest && ++badRow >= 4) outOfReach = true;
        }
    }
    Pic pic;   // the screen at the start of this round
    Pic Part(Pic like) { var p = new Pic { X = like.X, Y = like.Y, W = like.W, H = like.H, P = new int[like.P.Length] }; for (int j = 0; j < p.H; j++) Array.Copy(pic.P, (p.Y + j) * pic.W + p.X, p.P, j * p.W, p.W); return p; }
    static int Changed(Pic a, Pic b, int level) { int n = 0; for (int i = 0; i < Math.Min(a.P.Length, b.P.Length); i++) if (Diff(a.P[i], b.P[i]) > level) n++; return n; }

    // Once three buildings are measured and their edges agree on one grid of tiles, later ones need far fewer looks.
    readonly List<Box> boxes = new List<Box>(); bool exact, grid; double ox, oy;
    void Grid() {
        grid = false; double t = Tile(); if (boxes.Count < 3) return;
        int most = 0; double least = 9, small = boxes.Min(q => Math.Max(q.W, q.H));
        for (int k = 1; k <= 5 && most < boxes.Count; k++)   // the smallest one measured may itself be several tiles wide
            for (double s = small / k * 0.98; s < small / k * 1.3 && s > 9; s += 0.05) foreach (var a in boxes) {
                double ax = a.Cx - Half(a.W, s), ay = a.Cy - Half(a.H, s), sx = 0, sy = 0, off = 0; int n = 0;
                foreach (var b in boxes) {
                    double u = (b.Cx - Half(b.W, s) - ax) / s, v = (b.Cy - Half(b.H, s) - ay) / s; u -= Math.Round(u); v -= Math.Round(v);
                    if (Math.Abs(u) < 0.1 && Math.Abs(v) < 0.1 && Whole(b.W / s) && Whole(b.H / s)) { n++; sx += u; sy += v; off += Math.Abs(u) + Math.Abs(v); }
                }
                if (n < 3 || n < boxes.Count * 0.6 || n < most || (n == most && off / n >= least)) continue;
                most = n; least = off / n; grid = true; tile = s; ox = ax + sx / n * s; oy = ay + sy / n * s;
            }
    }
    static bool Whole(double tiles) { double gap = Math.Max(1, Math.Ceiling(tiles - 0.3)) - tiles; return gap > -0.08 && gap < 0.45; }   // marks are a little smaller than the building
    // odd sizes have their middle in the middle of a tile, even ones on a line
    static double Half(int size, double s) { return Math.Max(1, Math.Ceiling(size / s - 0.3)) % 2 == 1 ? s / 2 : 0; }
    void Snap(Box b) {
        double nw = Math.Max(1, Math.Ceiling(b.W / tile - 0.3)), nh = Math.Max(1, Math.Ceiling(b.H / tile - 0.3));
        double sx = ox + (nw % 2 == 1 ? tile / 2 : 0), sy = oy + (nh % 2 == 1 ? tile / 2 : 0);
        double x = sx + Math.Round((b.Cx - sx) / tile) * tile, y = sy + Math.Round((b.Cy - sy) / tile) * tile;
        b.W = (int)Math.Round(nw * tile); b.H = (int)Math.Round(nh * tile); b.X = (int)Math.Round(x - b.W / 2.0); b.Y = (int)Math.Round(y - b.H / 2.0);
    }
    double tile; public double Found { get { return Tile(); } }
    double Tile() {
        if (grid) return tile;   // pixels per tile, from the smallest things seen
        if (known.Count == 0) return 0; double min = known.Min(t => Math.Max(t.W, t.H));
        return known.Select(t => (double)Math.Max(t.W, t.H)).Where(v => v <= min * 1.35).Max();
    }

    public string Run() {
        for (int round = 0; round < 4; round++) {
            outOfReach = false; badRow = 0; foreach (var t in known) { if (round == 0) t.Hover = t.Hand = null; t.Fails = 0; if (round == 0) t.Missing = false; }
            if (round == 0) {
                if (!Spot()) return "I can't find a spot to empty the hand on. Stand on natural ground (not ore, water or concrete) and press the key again.";
            }
            Clear(); g.Wait(look); Check();
            pic = g.Grab(0, 0, g.W, g.H); var sum = Sums(pic); int before = Built, tries = 0, empty = 0;
            var gone = new bool[g.W * g.H]; var seeds = new List<int>();
            for (int y = 6; y < g.H; y += 5) for (int x = 6; x < g.W; x += 5) if (!Covered(x, y) && Density(pic, sum, x, y, 4) > 0.6) seeds.Add(y * g.W + x);
            if (!grid) Calibrate(seeds, sum);
            foreach (int s in seeds.OrderBy(s => Math.Pow(s % g.W - cx, 2) + Math.Pow(s / g.W - cy, 2))) {
                int x = s % g.W, y = s / g.W; double size = Tile();
                if (gone[s] || (!grid && Density(pic, sum, x, y, 9) < 0.8)) continue;
                if (grid) { x = (int)(ox + (Math.Floor((x - ox) / tile) + 0.5) * tile); y = (int)(oy + (Math.Floor((y - oy) / tile) + 0.5) * tile); if (x < 7 || y < 7 || x > g.W - 8 || y > g.H - 8) continue; if (gone[y * g.W + x]) { Blank(gone, s % g.W - 4, s / g.W - 4, 9, 9); continue; } }
                if (outOfReach || (size > 0 && Math.Sqrt((x - cx) * (double)(x - cx) + (y - cy) * (double)(y - cy)) > size * 10.3)) break;
                if (empty > 30 && Built == 0) return "I see something blue, but no ghosts that can be picked near you.";
                var b = Match(pic, x, y);
                if (b == null) {
                    Clear(); g.Wait(look); Check(); var near = g.Grab(x - 6, y - 6, 13, 13);
                    if (Density(near, Sums(near), x, y, 6) < (grid ? 0.1 : 0.5)) { Blank(gone, x - 3, y - 3, 7, 7); continue; }   // built in the meantime
                    b = Measure(x, y, (u, v) => Density(pic, sum, u, v, (int)(Tile() * 0.4)) > 0.12);
                    if (b == null) { empty++; int k = grid ? (int)(tile / 2) : empty > 5 ? 16 : 5; Blank(gone, x - k, y - k, 2 * k + 1, 2 * k + 1); continue; }   // water, or the top of something tall
                    Measured++; b.T = new Template { W = b.W, H = b.H, P = Cut(pic, b) }; known.Add(b.T); if (exact) { boxes.Add(b); Grid(); }
                }
                if (grid) Snap(b);
                if (!Inside(gone, b)) { Blank(gone, x - 4, y - 4, 9, 9); continue; }   // the rim of one that is done already
                Blank(gone, b.X, b.Y, b.W, b.H);
                if (b.T.Missing || b.T.Fails >= 3 || Covered(b.Cx, b.Cy)) continue;
                if (size > 0 && Math.Abs(b.Cx - cx) < b.W / 2.0 + size * 0.5 && Math.Abs(b.Cy - cy) < b.H / 2.0 + size * 0.5) { under.Add(((int)b.Cy << 16) + (int)b.Cx); continue; }   // where the player stands
                int f; if (tried.TryGetValue(Place(b, 0), out f) && f > 1 && grid) continue;
                tries++; Place(b);
            }
            Clear(); g.Wait(look); Check();
            if (tries == 0 || Built == before) break;
        }
        string items = NoItem > 0 ? " Some were left: pressing the pipette key on them gave no item, so you probably do not carry it." : "";
        if (under.Count > 0) items += " " + under.Count + " left where you stand: step aside and press the key again.";
        return Built == 0 && Measured == 0 && NoItem == 0 ? "No ghosts found near you." : Built + " built." + items;
    }
    bool Inside(bool[] gone, Box b) { int i = (int)b.Cy * g.W + (int)b.Cx; return i >= 0 && i < gone.Length && !gone[i]; }
    // Measures a few ghosts that stand apart, to learn the size of a tile and where tiles start.
    void Calibrate(List<int> seeds, int[] sum) {
        Func<int, int, int, int, double> far = (a, b, c, e) => Math.Sqrt((a - c) * (double)(a - c) + (b - e) * (double)(b - e));
        var good = seeds.Where(s => Density(pic, sum, s % g.W, s / g.W, 8) > 0.85).ToList(); var used = new List<int>();
        for (int n = 0; n < 12 && !grid && good.Count > 0; n++) {
            double near = good.Min(s => far(s % g.W, s / g.W, cx, cy)), size = boxes.Count == 0 ? 0 : boxes.Min(q => Math.Max(q.W, q.H));
            var pool = used.Count == 0 ? good : good.Where(s => far(s % g.W, s / g.W, cx, cy) < near + Math.Max(40, Math.Min(size * 5, g.H * 0.3))).ToList();
            int pick = used.Count == 0 ? good.OrderBy(s => far(s % g.W, s / g.W, cx, cy)).First() : pool.OrderByDescending(s => used.Min(u => far(s % g.W, s / g.W, u % g.W, u / g.W))).First();
            int x = pick % g.W, y = pick / g.W; used.Add(pick); Clear(); g.Wait(look); var b = Measure(x, y, null);
            if (b == null) { good.RemoveAll(s => far(s % g.W, s / g.W, x, y) < 12); continue; }
            Measured++; good.RemoveAll(s => s % g.W >= b.X && s % g.W < b.X + b.W && s / g.W >= b.Y && s / g.W < b.Y + b.H);
            b.T = new Template { W = b.W, H = b.H, P = Cut(pic, b) }; known.Add(b.T); boxes.Add(b); Grid();
        }
    }
    readonly Dictionary<int, int> tried = new Dictionary<int, int>();
    int Place(Box b, int unused) { double t = Math.Max(8, Tile()); return grid ? (int)Math.Floor((b.Cy - oy) / t + 0.25) * 1000 + (int)Math.Floor((b.Cx - ox) / t + 0.25) : -1; }
    void Blank(bool[] m, int x, int y, int w, int h) { for (int j = Math.Max(0, y); j < Math.Min(g.H, y + h); j++) for (int i = Math.Max(0, x); i < Math.Min(g.W, x + w); i++) m[j * g.W + i] = true; }
    static int[] Cut(Pic p, Box b) { var r = new int[b.W * b.H]; for (int j = 0; j < b.H; j++) for (int i = 0; i < b.W; i++) { int x = Math.Max(0, Math.Min(p.W - 1, b.X - p.X + i)), y = Math.Max(0, Math.Min(p.H - 1, b.Y - p.Y + j)); r[j * b.W + i] = p.P[y * p.W + x]; } return r; }

    void Place(Box b) {
        Clear(); int x = (int)Math.Round(b.Cx), y = (int)Math.Round(b.Cy), rx = (int)(b.W * 1.1), ry = (int)(b.H * 1.1);
        g.Move(x, y); Pic h = null;
        if (b.T.Hand == null) { g.Wait(look); h = g.Grab(x - rx, y - ry, 2 * rx, 2 * ry); } else g.Wait(d);
        g.Key(); g.Wait(Math.Max(d, look)); var c = g.Grab(x - rx, y - ry, 2 * rx, 2 * ry); Check();
        if (b.T.Hand == null) {
            // With the item in the hand, the game draws the building over the ghost. Only the key may have made the difference.
            var start = Part(c); int inside = 0, outside = 0, ni = 0, no = 0;
            for (int i = 0; i < c.P.Length; i++) {
                double u = Math.Abs(c.X + i % c.W - b.Cx) / b.W, v = Math.Abs(c.Y + i / c.W - b.Cy) / b.H; bool ch = Diff(h.P[i], c.P[i]) > 30;
                if (u < 0.5 && v < 0.5) { if (u > 0.25 && v > 0.25) continue; ni++; if (ch) inside++; }
                else if (u > 0.65 || v > 0.65) { if (Blue(start.P[i])) continue; no++; if (ch) outside++; }   // other ghosts may have been built since
            }
            if (inside < 0.15 * ni) { b.T.Missing = ++b.T.Fails >= 2; NoItem++; return; }
            if (outside > 0.45 * no) { b.T.Fails = 3; return; }   // something bigger than the ghost is in the hand, such as a drill picked from ore
            b.T.Hover = Cut(h, b); b.T.Hand = Cut(c, b);
        } else {
            var now = Cut(c, b); long hover = 0, hand = 0; for (int i = 0; i < now.Length; i++) { hover += Diff(now[i], b.T.Hover[i]); hand += Diff(now[i], b.T.Hand[i]); }
            if (hover <= hand) { b.T.Missing = ++b.T.Fails >= 2; NoItem++; return; }
        }
        g.Click(); last = b;
    }

    // Moves the mouse out from the ghost until the game selects something else. That gives its exact edges.
    Box Measure(int x, int y, Func<int, int, bool> blue) {
        int r = Math.Min(420, Math.Max(Math.Max(150, g.H / 6), (int)(Tile() * 5)));
        exact = true; var park = g.Grab(x - r, y - r, 2 * r, 2 * r);
        g.Move(x, y);
        g.Wait(look); var on = g.Grab(x - r, y - r, 2 * r, 2 * r); g.Wait(look); var again = g.Grab(x - r, y - r, 2 * r, 2 * r);
        // What the game draws around the selected building: it differs from before, and it stays.
        var mark = new List<int>();
        for (int i = 0; i < on.P.Length; i++) if (Diff(on.P[i], park.P[i]) > 60 && Diff(on.P[i], again.P[i]) < 30) mark.Add(i);
        if (mark.Count < 24) return null;
        Func<Pic, bool> marked = p => mark.Count(i => Diff(p.P[i], on.P[i]) < Diff(p.P[i], park.P[i])) > mark.Count * 0.6;
        g.Move(sx, sy);
        if (timed) { g.Wait(look); if (marked(g.Grab(x - r, y - r, 2 * r, 2 * r))) return null; }   // only something that flickers
        else {   // see how long the mark takes to go away
            long start = g.Now, t = 0;
            do { g.Wait(5); t = g.Now - start; } while (t < 400 && marked(g.Grab(x - r, y - r, 2 * r, 2 * r)));
            if (t >= 400) return null;
            look = (int)Math.Min(300, Math.Max(d, t) * 1.25 + 15); timed = true;
        }
        Func<int, int, bool> same = (px, py) => {
            if (Covered(px, py)) return false;
            g.Move(px, py); g.Wait(look); return marked(g.Grab(x - r, y - r, 2 * r, 2 * r));
        };
        Func<int, int, int> edge = (dx, dy) => {
            int lo = 0, hi = 6; while (hi < r && same(x + dx * hi, y + dy * hi)) { lo = hi; hi *= 2; }
            hi = Math.Min(hi, r); while (hi - lo > 1) { int m = (lo + hi) / 2; if (same(x + dx * m, y + dy * m)) lo = m; else hi = m; }
            return lo;
        };
        if (grid) {   // the size of a tile and where tiles start are known: whole tiles are enough
            double t = Tile(), tx = ox + (Math.Floor((x - ox) / t) + 0.5) * t, ty = oy + (Math.Floor((y - oy) / t) + 0.5) * t; int q = (int)(t * 0.28);
            if (same((int)tx - q, (int)ty - q) && same((int)tx + q, (int)ty + q)) {
                Func<int, int, int> go = (dx, dy) => { int n = 0; while (n < 9 && blue((int)(tx + dx * t * (n + 1)), (int)(ty + dy * t * (n + 1))) && same((int)(tx + dx * t * (n + 1)), (int)(ty + dy * t * (n + 1)))) n++; return n; };
                int a = go(-1, 0), e = go(1, 0), u = go(0, -1), v = go(0, 1);
                exact = false; return new Box { X = (int)Math.Round(tx - (a + 0.5) * t), Y = (int)Math.Round(ty - (u + 0.5) * t), W = (int)Math.Round((a + e + 1) * t), H = (int)Math.Round((u + v + 1) * t) };
            }
        }
        int left = edge(-1, 0), right = edge(1, 0), up = edge(0, -1), down = edge(0, 1);
        var b = new Box { X = x - left, Y = y - up, W = left + right + 1, H = up + down + 1 };
        return b.W < 7 || b.H < 7 || b.W > 6 * b.H || b.H > 6 * b.W || Math.Max(Math.Max(left, right), Math.Max(up, down)) >= r - 2 ? null : b;
    }

    // Looks for a ghost that looks like one measured before, so that each kind is measured only once.
    Box Match(Pic p, int x, int y) {
        Box best = null; double top = 0.85;
        foreach (var t in known) {
            int step = Math.Max(1, (int)Math.Sqrt(t.W * t.H / 200.0)), sh = Math.Max(1, Math.Min(t.W, t.H) / 16);
            int bx = 0, by = 0; double bs = 0.75;
            for (int oy = 0; oy < t.H; oy += sh) for (int ox = 0; ox < t.W; ox += sh) { double s = Alike(p, t, x - ox, y - oy, step); if (s > bs) { bs = s; bx = x - ox; by = y - oy; } }
            if (bs <= 0.75) continue;
            int mx = bx, my = by; for (int oy = -sh; oy <= sh; oy++) for (int ox = -sh; ox <= sh; ox++) { double s = Alike(p, t, mx + ox, my + oy, step); if (s > bs) { bs = s; bx = mx + ox; by = my + oy; } }
            if (bs > top) { top = bs; best = new Box { X = bx, Y = by, W = t.W, H = t.H, T = t }; }
        }
        return best;
    }
    public static double Alike(Pic p, Template t, int x, int y, int step) {
        if (x < 0 || y < 0 || x + t.W > p.W || y + t.H > p.H) return 0;
        double n = 0, a = 0, b = 0, aa = 0, bb = 0, ab = 0;
        for (int j = step / 2; j < t.H; j += step) for (int i = step / 2; i < t.W; i += step) {
            int u = t.P[j * t.W + i], v = p.P[(y + j) * p.W + x + i];
            for (int k = 0; k <= 16; k += 8) { double c = u >> k & 255, e = v >> k & 255; if (k == 0) { c -= 45; e -= 45; } else if (k == 16) { c += 45; e += 45; } n++; a += c; b += e; aa += c * c; bb += e * e; ab += c * e; }
        }
        double va = aa - a * a / n, vb = bb - b * b / n; return va < 1 || vb < 1 ? 0 : (ab - a * b / n) / Math.Sqrt(va * vb);
    }
}
