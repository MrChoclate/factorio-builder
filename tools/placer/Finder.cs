// Finds ghosts on the screen by their blue tint and builds them, with no blueprint string and no aiming.
// It talks to the game only through IGame, so Test2.cs can play it against a model of the game.
using System;
using System.Collections.Generic;
using System.Linq;

public class Pic { public int X, Y, W, H; public int[] P; public int At(int x, int y) { return P[(y - Y) * W + x - X]; }
    public Pic Near(int x, int y, int r) { int a = Math.Max(X, x - r), b = Math.Max(Y, y - r), c = Math.Min(X + W, x + r), d = Math.Min(Y + H, y + r); var p = new Pic { X = a, Y = b, W = c - a, H = d - b, P = new int[(c - a) * (d - b)] }; for (int j = 0; j < p.H; j++) Array.Copy(P, (b - Y + j) * W + a - X, p.P, j * p.W, p.W); return p; }
}

public interface IGame {
    int W { get; } int H { get; }
    Pic Grab(int x, int y, int w, int h);   // the picture of this part of the game, clipped to it
    void Move(int x, int y); void Key(); void Click(); void Escape();
    void Press(int x, int y);   // in one go: button up, mouse to here, button down
    void Release(); bool Free();   // Free: the player may use the mouse; false while they do
    int Walk();   // which walking keys are down
    void Wait(int ms);
    void Say(string s); long Now { get; }   // ms
}
public class StopException : Exception { public StopException(string s) : base(s) { } }

// One look of a ghost. W and H in pixels, NW and NH in tiles.
public class Template {
    public int W, H, NW, NH; public int[] P; public double Tile, Share; public Kind K;
    int[] at; float[] val;   // the points that are compared: the ghost and its rim, each colour less its average, scaled
    public void Ready() {
        int grow = Math.Max(1, Math.Min(W, H) / 16), blue = 0; var m = new bool[W * H];
        for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) if (Finder.Ghost(P[y * W + x])) { blue++; for (int j = Math.Max(0, y - grow); j <= Math.Min(H - 1, y + grow); j++) for (int i = Math.Max(0, x - grow); i <= Math.Min(W - 1, x + grow); i++) m[j * W + i] = true; }
        Share = blue / (double)(W * H); var l = Enumerable.Range(0, W * H).Where(i => m[i]).ToList(); if (l.Count < W * H * 0.15) l = Enumerable.Range(0, W * H).ToList();
        int keep = Math.Min(320, l.Count); at = Enumerable.Range(0, keep).Select(i => l[(int)((i * 0.6180339887 % 1) * l.Count)]).Distinct().ToArray();
        val = new float[at.Length * 3]; double all = 0;
        for (int c = 0; c < 3; c++) { double mean = at.Average(i => (double)(P[i] >> c * 8 & 255)); for (int k = 0; k < at.Length; k++) { double v = (P[at[k]] >> c * 8 & 255) - mean; val[k * 3 + c] = (float)v; all += v * v; } }
        float f = (float)(1 / Math.Sqrt(Math.Max(1, all))); for (int k = 0; k < val.Length; k++) val[k] *= f;
    }
    // How much the picture at this place looks like the template: 1 is the same.
    public double Like(Pic p, int x, int y) {
        x -= p.X; y -= p.Y; if (x < 0 || y < 0 || x + W > p.W || y + H > p.H) return 0;
        float ab = 0; double r = 0, g = 0, b = 0, q = 0; int start = y * p.W + x, n = at.Length;
        for (int k = 0; k < n; k++) { int i = at[k], v = p.P[start + i / W * p.W + i % W], c0 = v & 255, c1 = v >> 8 & 255, c2 = v >> 16 & 255; ab += val[k * 3] * c0 + val[k * 3 + 1] * c1 + val[k * 3 + 2] * c2; b += c0; g += c1; r += c2; q += c0 * c0 + c1 * c1 + c2 * c2; }
        q -= (r * r + g * g + b * b) / n; return q < 1 ? 0 : ab / Math.Sqrt(q);
    }
}
// Ghosts that the same item in the hand builds, in the same direction.
public class Kind { public int[] Hover, Hand; public Template Look; public bool Flips, Checked, Good;   // Good: has built something
    public int Fails; public long Until; }

public partial class Finder {
    readonly IGame g; readonly int d, cx, cy; readonly List<Template> known;
    int look = 200; bool timed; double raw = 90;   // how long the screen needs to show what the mouse did; measured on the first ghost
    public int Lag { get { return look; } }
    public int Built, Measured; 
    class Box { public int X, Y, W, H; public Template T; public double Cx { get { return X + W / 2.0; } } public double Cy { get { return Y + H / 2.0; } } }

    public Finder(IGame game, int delay, List<Template> templates) { g = game; d = Math.Max(34, delay);   // at least two frames of the game between any two things it has to notice
        known = templates; cx = g.W / 2; cy = g.H / 2; }

    // Ghosts are drawn through a blue filter that takes most of the red away.
    public static bool Blue(int p) { int r = p >> 16 & 255, q = p >> 8 & 255, b = p & 255; return b > r * 1.25 + 12 && q > r * 1.1 + 6 && b > 45; }
    // The same, and the green that orange and yellow parts turn into.
    public static bool Ghost(int p) { int r = p >> 16 & 255, q = p >> 8 & 255, b = p & 255; return (b > r * 1.25 + 12 && q > r * 1.1 + 6 && b > 45) || (q > r * 1.35 + 15 && b > r * 0.75); }
    static int Diff(int a, int b) { return Math.Max(Math.Abs((a >> 16 & 255) - (b >> 16 & 255)), Math.Max(Math.Abs((a >> 8 & 255) - (b >> 8 & 255)), Math.Abs((a & 255) - (b & 255)))); }

    public static int[] Sums(Pic p) {
        int w = p.W + 1; var s = new int[w * (p.H + 1)];
        for (int y = 0; y < p.H; y++) { int row = 0; for (int x = 0; x < p.W; x++) { if (Ghost(p.P[y * p.W + x])) row++; s[(y + 1) * w + x + 1] = s[y * w + x + 1] + row; } }
        return s;
    }
    static double Density(Pic p, int[] s, int x, int y, int r) {
        int x0 = Math.Max(0, x - p.X - r), y0 = Math.Max(0, y - p.Y - r), x1 = Math.Min(p.W, x - p.X + r + 1), y1 = Math.Min(p.H, y - p.Y + r + 1), w = p.W + 1;
        return x1 <= x0 || y1 <= y0 ? 0 : (s[y1 * w + x1] - s[y0 * w + x1] - s[y1 * w + x0] + s[y0 * w + x0]) / (double)((x1 - x0) * (y1 - y0));
    }
    bool Covered(double x, double y) { return x < 4 || y < 4 || x > g.W - 4 || y > g.H - 4 || (y > g.H * 0.88 && Math.Abs(x - cx) < g.W * 0.33) || (x > g.W * 0.85 && y < g.H * 0.33); }

    // Empties the hand over the character, where there is nothing to pick up, and looks at what the last click did.
    void Clear() { g.Move(sx, sy); Pause(d); g.Key(); Pause(d); }
    int sx, sy;
    // Looks for a spot where the key only empties the hand. On ore, water, concrete and so on it picks something up, and the next press would drop it again.
    bool Spot() {
        int a = Math.Max(24, g.H / 16); g.Move(cx, cy); Pause(look); var all = g.Grab(0, 0, g.W, g.H); var sum = Sums(all); var l = new List<int[]> { new[] { cx, cy } };
        for (int v = a; v < g.H - a; v += a / 2) for (int u = a; u < g.W - a; u += a / 2) if (!Covered(u, v) && Density(all, sum, u, v, 11) < 0.01) l.Add(new[] { u, v });
        l = l.OrderBy(q => (q[0] - cx) * (q[0] - cx) + (q[1] - cy) * (q[1] - cy)).ToList(); var tried = new List<int[]>();
        foreach (var o in l) {
            if (tried.Count > 9) break; if (tried.Any(q => Math.Abs(q[0] - o[0]) + Math.Abs(q[1] - o[1]) < a)) continue; tried.Add(o);
            sx = o[0]; sy = o[1]; g.Move(sx, sy); Pause(look); var p = g.Grab(sx - 8, sy - 8, 17, 17);
            if (p.P.Count(Blue) > 15) { Note("spot " + o[0] + "," + o[1] + " blue"); continue; }
            Clear(); Pause(look); var one = g.Grab(sx - a, sy - a, 2 * a, 2 * a); g.Key(); Pause(look); var two = g.Grab(sx - a, sy - a, 2 * a, 2 * a); g.Key(); Pause(look); var three = g.Grab(sx - a, sy - a, 2 * a, 2 * a);
            int ab = Changed(one, two, 30), ac = Changed(one, three, 30);
            if (ab < 40 || ab < 2 * ac) {   // nor does anything follow the mouse: no building under it, nothing in the hand
                int ux = sx < cx ? sx + 3 * a : sx - 3 * a; var near = g.Grab(sx - a / 2, sy - a / 2, a, a); g.Move(ux, sy); Pause(look); var gone = g.Grab(sx - a / 2, sy - a / 2, a, a); g.Move(sx, sy); Pause(d);
                if (Changed(near, gone, 30) < 40) return true;
            } Note("spot " + o[0] + "," + o[1] + " ab " + ab + " ac " + ac); // nothing comes and goes with the key
        }
        return false;
    }
    // A click with an empty hand opens the building's window. Close it again.
    static double Grey(Pic p) { int n = 0; foreach (int v in p.P) { int r = v >> 16 & 255, q = v >> 8 & 255, b = v & 255; if (r > 28 && r < 72 && Math.Abs(r - q) < 4 && Math.Abs(r - b) < 4) n++; } return n / (double)p.P.Length; }
    Pic pic;   // the screen at the start of this round
    Pic Part(Pic like) { var p = new Pic { X = like.X, Y = like.Y, W = like.W, H = like.H, P = new int[like.P.Length] }; for (int j = 0; j < p.H; j++) Array.Copy(pic.P, (p.Y + j) * pic.W + p.X, p.P, j * p.W, p.W); return p; }
    static int Changed(Pic a, Pic b, int level) { int n = 0; for (int i = 0; i < Math.Min(a.P.Length, b.P.Length); i++) if (Diff(a.P[i], b.P[i]) > level) n++; return n; }

    // Once three buildings are measured and their edges agree on one grid of tiles, later ones need far fewer looks.
    readonly List<Box> boxes = new List<Box>(); bool exact, grid; double ox, oy;
    void Grid() {
        grid = false; double t = Tile(); if (boxes.Count < 4) return;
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
        for (int go = 0; go < 2 && grid; go++) {   // the line through the middles of the buildings gives the exact size
            double su = 0, sp = 0, sv = 0, sq = 0, uu = 0, up = 0; int n = 0; var l = new List<double[]>();
            foreach (var b in boxes) { double u = (b.Cx - Half(b.W, tile) - ox) / tile, v = (b.Cy - Half(b.H, tile) - oy) / tile; if (Math.Abs(u - Math.Round(u)) < 0.2 && Math.Abs(v - Math.Round(v)) < 0.2) l.Add(new[] { Math.Round(u), b.Cx, Math.Round(v), b.Cy, Half(b.W, tile) / tile, Half(b.H, tile) / tile }); }
            n = l.Count; if (n < 3) break; foreach (var q in l) { q[0] += q[4]; q[2] += q[5]; su += q[0]; sp += q[1]; sv += q[2]; sq += q[3]; }
            foreach (var q in l) { uu += Math.Pow(q[0] - su / n, 2) + Math.Pow(q[2] - sv / n, 2); up += (q[0] - su / n) * (q[1] - sp / n) + (q[2] - sv / n) * (q[3] - sq / n); }
            if (uu < 20) break; tile = up / uu; ox = (sp - su * tile) / n; oy = (sq - sv * tile) / n;
        }
    }
    static bool Whole(double tiles) { double gap = Math.Max(1, Math.Ceiling(tiles - 0.3)) - tiles; return gap > -0.08 && gap < 0.45; }   // marks are a little smaller than the building
    // odd sizes have their middle in the middle of a tile, even ones on a line
    static double Half(double size, double s) { return Math.Max(1, Math.Ceiling(size / s - 0.3)) % 2 == 1 ? s / 2 : 0; }
    void Snap(Box b) {
        double nw = Math.Max(1, Math.Ceiling(b.W / tile - 0.3)), nh = Math.Max(1, Math.Ceiling(b.H / tile - 0.3));
        double sx = ox + (nw % 2 == 1 ? tile / 2 : 0), sy = oy + (nh % 2 == 1 ? tile / 2 : 0);
        double x = sx + Math.Round((b.Cx - sx) / tile) * tile, y = sy + Math.Round((b.Cy - sy) / tile) * tile;
        b.W = (int)Math.Round(nw * tile); b.H = (int)Math.Round(nh * tile); b.X = (int)Math.Round(x - b.W / 2.0); b.Y = (int)Math.Round(y - b.H / 2.0);
    }
    double tile; public double Found { get { return Tile(); } }
    double Tile() {
        if (grid) return tile;   // pixels per tile, from the smallest things seen
        if (boxes.Count == 0) return 0; double min = boxes.Min(t => Math.Max(t.W, t.H));
        return boxes.Select(t => (double)Math.Max(t.W, t.H)).Where(v => v <= min * 1.35).Max();
    }

    // Measures a few ghosts that stand apart, to learn the size of a tile and where tiles start.
    void Calibrate(List<int> seeds, int[] sum) {
        Func<int, int, int, int, double> far = (a, b, c, e) => Math.Sqrt((a - c) * (double)(a - c) + (b - e) * (double)(b - e));
        var good = seeds.Where(s => Density(pic, sum, s % g.W, s / g.W, 8) > 0.85).ToList(); var used = new List<int>();
        for (int n = 0; n < 12 && !grid && good.Count > 0; n++) {
            double near = good.Min(s => far(s % g.W, s / g.W, cx, cy)), size = boxes.Count == 0 ? 0 : boxes.Min(q => Math.Max(q.W, q.H));
            var pool = used.Count == 0 ? good : good.Where(s => far(s % g.W, s / g.W, cx, cy) < near + Math.Max(40, Math.Min(size * 5, g.H * 0.3))).ToList();
            int pick = used.Count == 0 ? good.OrderBy(s => far(s % g.W, s / g.W, cx, cy)).First() : pool.OrderByDescending(s => used.Min(u => far(s % g.W, s / g.W, u % g.W, u / g.W))).First();
            int x = pick % g.W, y = pick / g.W; used.Add(pick); Clear(); Pause(look); var b = Measure(x, y, null);
            if (b == null) { good.RemoveAll(s => far(s % g.W, s / g.W, x, y) < 12); continue; }
            Measured++; good.RemoveAll(s => s % g.W >= b.X && s % g.W < b.X + b.W && s / g.W >= b.Y && s / g.W < b.Y + b.H);
            boxes.Add(b); Grid();
        }
    }
    static int[] Cut(Pic p, Box b) { var r = new int[b.W * b.H]; for (int j = 0; j < b.H; j++) for (int i = 0; i < b.W; i++) { int x = Math.Max(0, Math.Min(p.W - 1, b.X - p.X + i)), y = Math.Max(0, Math.Min(p.H - 1, b.Y - p.Y + j)); r[j * b.W + i] = p.P[y * p.W + x]; } return r; }

    // Moves the mouse out from the ghost until the game selects something else. That gives its exact edges.
    Box Measure(int x, int y, Func<int, int, bool> blue) {
        int r = Math.Min(420, Math.Max(Math.Max(150, g.H / 6), (int)(Tile() * 5)));
        exact = true; var park = g.Grab(x - r, y - r, 2 * r, 2 * r);
        g.Move(x, y);
        Pause(look); var on = g.Grab(x - r, y - r, 2 * r, 2 * r); Pause(look); var again = g.Grab(x - r, y - r, 2 * r, 2 * r);
        // What the game draws around the selected building: it differs from before, and it stays.
        var mark = new List<int>();
        for (int i = 0; i < on.P.Length; i++) if (Diff(on.P[i], park.P[i]) > 60 && Diff(on.P[i], again.P[i]) < 30) mark.Add(i);
        if (mark.Count < 24) return null;
        Func<Pic, bool> marked = p => mark.Count(i => Diff(p.P[i], on.P[i]) < Diff(p.P[i], park.P[i])) > mark.Count * 0.6;
        g.Move(sx, sy);
        if (timed) { Pause(look); if (marked(g.Grab(x - r, y - r, 2 * r, 2 * r))) return null; }   // only something that flickers
        else {   // see how long the mark takes to go away
            long start = g.Now, t = 0;
            do { Pause(5); t = g.Now - start; } while (t < 400 && marked(g.Grab(x - r, y - r, 2 * r, 2 * r)));
            if (t >= 400) return null;
            raw = t; look = (int)Math.Min(300, Math.Max(d, t) * 1.25 + 15); timed = true;
        }
        Func<int, int, bool> same = (px, py) => {
            if (Covered(px, py)) return false;
            g.Move(px, py); Pause(look); return marked(g.Grab(x - r, y - r, 2 * r, 2 * r));
        };
        Func<int, int, int> edge = (dx, dy) => {
            int lo = 0, hi = 6; while (hi < r && same(x + dx * hi, y + dy * hi)) { lo = hi; hi *= 2; }
            hi = Math.Min(hi, r); while (hi - lo > 1) { int m = (lo + hi) / 2; if (same(x + dx * m, y + dy * m)) lo = m; else hi = m; }
            return lo;
        };
        // the mark's corners are usually where the building ends: check that a few pixels to both sides
        int ax = 9999, ay = 9999, bx = -1, by = -1; foreach (int i in mark) { int u = i % on.W, v = i / on.W; ax = Math.Min(ax, u); bx = Math.Max(bx, u); ay = Math.Min(ay, v); by = Math.Max(by, v); }
        ax += on.X; bx += on.X; ay += on.Y; by += on.Y; int cxx = (ax + bx) / 2, cyy = (ay + by) / 2;
        if (grid) {   // the size of a tile and where tiles start are known: whole tiles are enough
            double t = Tile(), tx = ox + (Math.Floor((x - ox) / t) + 0.5) * t, ty = oy + (Math.Floor((y - oy) / t) + 0.5) * t; int q = (int)(t * 0.28);
            double ww = (bx - ax + 1) / t, hh = (by - ay + 1) / t, nw = Math.Max(1, Math.Ceiling(ww - 0.3)), nh = Math.Max(1, Math.Ceiling(hh - 0.3));
            if (Whole(ww) && Whole(hh) && ax < x && bx > x && ay < y && by > y && nw < 10 && nh < 10) {   // the mark has the size of whole tiles: two corners are enough to be sure
                double lx = ox + Math.Round(((ax + bx + 1) / 2.0 - nw * t / 2 - ox) / t) * t, ly = oy + Math.Round(((ay + by + 1) / 2.0 - nh * t / 2 - oy) / t) * t;
                if ((nw == 1 && nh == 1) || (same((int)(lx + t / 2), (int)(ly + t / 2)) && same((int)(lx + (nw - 0.5) * t), (int)(ly + (nh - 0.5) * t)))) return new Box { X = (int)Math.Round(lx), Y = (int)Math.Round(ly), W = (int)Math.Round(nw * t), H = (int)Math.Round(nh * t) };
            }
            if (same((int)tx - q, (int)ty - q) && same((int)tx + q, (int)ty + q)) {
                Func<int, int, int> go = (dx, dy) => { int n = 0; while (n < 9 && blue((int)(tx + dx * t * (n + 1)), (int)(ty + dy * t * (n + 1))) && same((int)(tx + dx * t * (n + 1)), (int)(ty + dy * t * (n + 1)))) n++; return n; };
                int a = go(-1, 0), e = go(1, 0), u = go(0, -1), v = go(0, 1);
                exact = false; return new Box { X = (int)Math.Round(tx - (a + 0.5) * t), Y = (int)Math.Round(ty - (u + 0.5) * t), W = (int)Math.Round((a + e + 1) * t), H = (int)Math.Round((u + v + 1) * t) };
            }
        }
        if (ax < x && bx > x && ay < y && by > y && bx - ax > 9 && by - ay > 9 && same(ax + 4, cyy) && same(bx - 4, cyy) && same(cxx, ay + 4) && same(cxx, by - 4) && !same(ax - 4, cyy) && !same(bx + 4, cyy) && !same(cxx, ay - 4) && !same(cxx, by + 4))
            return new Box { X = ax, Y = ay, W = bx - ax + 1, H = by - ay + 1 };
        int left = edge(-1, 0), right = edge(1, 0), up = edge(0, -1), down = edge(0, 1);
        var b = new Box { X = x - left, Y = y - up, W = left + right + 1, H = up + down + 1 };
        return b.W < 7 || b.H < 7 || b.W > 6 * b.H || b.H > 6 * b.W || Math.Max(Math.Max(left, right), Math.Max(up, down)) >= r - 2 ? null : b;
    }

}
