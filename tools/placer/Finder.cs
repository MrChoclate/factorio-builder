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

    // Empties the hand. Where nothing moves and nothing stands, only an item in the hand makes a difference, so the picture tells whether there is one.
    void Spot() {
        int w = (int)Math.Max(24, grid ? tile * 1.5 : 36), tries = 0; var a = g.Grab(0, 0, g.W, g.H); Pause(130); var b = g.Grab(0, 0, g.W, g.H); var blue = Sums(a); var move = new int[(g.W + 1) * (g.H + 1)];
        for (int y = 0; y < g.H; y++) { int row = 0; for (int x = 0; x < g.W; x++) { if (Diff(a.P[y * g.W + x], b.P[y * g.W + x]) > 24) row++; move[(y + 1) * (g.W + 1) + x + 1] = move[y * (g.W + 1) + x + 1] + row; } }
        var l = new List<int[]>(); for (int v = w; v < g.H - w; v += w / 2) for (int u = w; u < g.W - w; u += w / 2) if (!Covered(u, v) && Math.Max(Math.Abs(u - cx), Math.Abs(v - cy)) > w && Density(a, move, u, v, w) < 0.01 && Density(a, blue, u, v, w / 2) < 0.01) l.Add(new[] { u, v });
        var used = new List<int[]>();
        foreach (var o in l.OrderBy(q => (q[0] - cx) * (q[0] - cx) + (q[1] - cy) * (q[1] - cy))) {
            if (used.Any(q => Math.Abs(q[0] - o[0]) + Math.Abs(q[1] - o[1]) < 2 * w)) continue; if (++tries > 6) break; used.Add(o); int n = Math.Max(14, w * w / 50);
            g.Move(o[0], o[1]); Pause(look); var zero = g.Grab(o[0] - w, o[1] - w, 2 * w, 2 * w); g.Key(); Pause(look); var one = g.Grab(o[0] - w, o[1] - w, 2 * w, 2 * w); g.Key(); Pause(look); var two = g.Grab(o[0] - w, o[1] - w, 2 * w, 2 * w); var bare = Part(a, one);
            int d0 = Changed(bare, zero, 30), d1 = Changed(bare, one, 30), d2 = Changed(bare, two, 30); Note("spot " + o[0] + "," + o[1] + " " + d0 + " " + d1 + " " + d2);
            if (d1 < n && d2 < n) return;          // nothing to pick here: the hand is empty
            if (d2 < n) return;                     // the key picks something here, but the second press dropped it
            if (d1 < n) { g.Key(); Pause(look); return; }
        }
        Note("no calm spot"); g.Key(); Pause(look);
    }
    // A click with an empty hand opens the building's window. Close it again.
    static double Grey(Pic p) { int n = 0; foreach (int v in p.P) { int r = v >> 16 & 255, q = v >> 8 & 255, b = v & 255; if (r > 28 && r < 72 && Math.Abs(r - q) < 4 && Math.Abs(r - b) < 4) n++; } return n / (double)p.P.Length; }
    Pic pic;   // the screen at the start of this round
    Pic Part(Pic from, Pic like) { var p = new Pic { X = like.X, Y = like.Y, W = like.W, H = like.H, P = new int[like.P.Length] }; for (int j = 0; j < p.H; j++) for (int i = 0; i < p.W; i++) { int x = p.X + i - from.X, y = p.Y + j - from.Y; if (x >= 0 && y >= 0 && x < from.W && y < from.H) p.P[j * p.W + i] = from.P[y * from.W + x]; } return p; }
    static int Changed(Pic a, Pic b, int level) { int n = 0; for (int i = 0; i < Math.Min(a.P.Length, b.P.Length); i++) if (Diff(a.P[i], b.P[i]) > level) n++; return n; }

    // Once three buildings are measured and their edges agree on one grid of tiles, later ones need far fewer looks.
    readonly List<Box> boxes = new List<Box>(); bool grid; double ox, oy;
    void Grid() {
        grid = false; double t = Tile(); if (boxes.Count < 4) return;
        int most = 0; double least = 9, small = boxes.Min(q => Math.Max(q.W, q.H));
        for (int k = 1; k <= 3 && most < boxes.Count * 0.8; k++)   // the smallest one measured may itself be several tiles wide
            for (double s = small / k * 0.94; s < small / k * 1.3 && s > 9; s += 0.05) foreach (var a in boxes) {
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
        var good = seeds.Where(s => Density(pic, sum, s % g.W, s / g.W, 5) > 0.7 && far(s % g.W, s / g.W, cx, cy) < g.H * 0.4).ToList(); var used = new List<int>();
        for (int n = 0; n < 24 && good.Count > 0 && !(grid && boxes.Count > 5); n++) {
            double near = good.Min(s => far(s % g.W, s / g.W, cx, cy)); var pool = good.Where(s => far(s % g.W, s / g.W, cx, cy) < near + g.H * 0.15).ToList();
            int pick = used.Count == 0 ? pool.OrderBy(s => far(s % g.W, s / g.W, cx, cy)).First() : pool.OrderByDescending(s => used.Min(u => far(s % g.W, s / g.W, u % g.W, u / g.W))).First();
            int x = pick % g.W, y = pick / g.W; used.Add(pick); var b = Measure(x, y); Note("box " + x + "," + y + (b == null ? " none" : " " + b.X + "," + b.Y + " " + b.W + "x" + b.H) + " lag " + raw);
            if (b == null) { good.RemoveAll(s => far(s % g.W, s / g.W, x, y) < 12); continue; }
            good.RemoveAll(s => s % g.W >= b.X && s % g.W < b.X + b.W && s / g.W >= b.Y && s / g.W < b.Y + b.H);
            if (boxes.All(q => q.X != b.X || q.Y != b.Y)) { boxes.Add(b); Grid(); }
        }
    }
    static int[] Cut(Pic p, Box b) { var r = new int[b.W * b.H]; for (int j = 0; j < b.H; j++) for (int i = 0; i < b.W; i++) { int x = Math.Max(0, Math.Min(p.W - 1, b.X - p.X + i)), y = Math.Max(0, Math.Min(p.H - 1, b.Y - p.Y + j)); r[j * b.W + i] = p.P[y * p.W + x]; } return r; }

    // Points at something and waits for the yellow corners that the game draws around it. They give its size and place, and how far the screen is behind.
    Box Measure(int x, int y) {
        if (Covered(x, y)) return null; int r = (int)(grid ? tile * 5.5 : 300); g.Move(x, y); long start = g.Now;
        while (true) {
            Pause(5); var b = Corners(g.Grab(x - r, y - r, 2 * r, 2 * r), x, y); double t = g.Now - start;
            if (b != null) { raw = Math.Max(20, Math.Max(t, timed ? raw * 0.9 : 0)); look = (int)Math.Min(300, raw * 1.25 + 20); timed = true; return b; }
            if (t > (timed ? Math.Max(200, raw * 2.5) : 400)) return null;
        }
    }
    public static string Seen(Pic p, int x, int y) { var b = Corners(p, x, y); return b == null ? "none" : b.X + "," + b.Y + " " + b.W + "x" + b.H; }
    static bool Yellow(int p) { int r = p >> 16 & 255, q = p >> 8 & 255, b = p & 255; return r > 200 && q > r * 0.74 && q <= r + 12 && b < 95; }
    static Box Corners(Pic p, int mx, int my) {
        var seen = new bool[p.W * p.H]; var q = new Queue<int>(); var at = new List<int[]>[4]; for (int i = 0; i < 4; i++) at[i] = new List<int[]>();   // top left, top right, bottom left, bottom right
        for (int s = 0; s < p.P.Length; s++) {
            if (seen[s] || !Yellow(p.P[s])) continue; var l = new List<int>(); seen[s] = true; q.Enqueue(s); int x0 = p.W, x1 = 0, y0 = p.H, y1 = 0;
            while (q.Count > 0) { int i = q.Dequeue(), x = i % p.W, y = i / p.W; l.Add(i); x0 = Math.Min(x0, x); x1 = Math.Max(x1, x); y0 = Math.Min(y0, y); y1 = Math.Max(y1, y); for (int v = Math.Max(0, y - 1); v <= Math.Min(p.H - 1, y + 1); v++) for (int u = Math.Max(0, x - 1); u <= Math.Min(p.W - 1, x + 1); u++) { int k = v * p.W + u; if (!seen[k] && Yellow(p.P[k])) { seen[k] = true; q.Enqueue(k); } } }
            int w = x1 - x0 + 1, h = y1 - y0 + 1; if (Math.Min(w, h) < 4 || Math.Max(w, h) > 70 || Math.Abs(w - h) > Math.Max(2, w / 4) || l.Count < 6) continue;
            var n = new double[4]; foreach (int i in l) n[((i / p.W - y0) * 2 >= h ? 2 : 0) + ((i % p.W - x0) * 2 >= w ? 1 : 0)]++;
            for (int k = 0; k < 4; k++) if (n[3 - k] < 0.12 * l.Count && n[k] > 0.2 * l.Count && n[k ^ 1] > 0.08 * l.Count && n[k ^ 2] > 0.08 * l.Count) at[k].Add(new[] { x0 + p.X, y0 + p.Y, x1 + p.X + 1, y1 + p.Y + 1 });
        }
        Box best = null; Func<List<int[]>, int, int, bool, bool, bool> has = (l, x, y, right, low) => l.Any(c => Math.Abs((right ? c[2] : c[0]) - x) < 4 && Math.Abs((low ? c[3] : c[1]) - y) < 4);
        for (int side = 0; side < 2; side++) foreach (var a in at[side]) foreach (var b in at[3 - side]) {
            int l = side == 0 ? a[0] : b[0], r = side == 0 ? b[2] : a[2], t = a[1], m = b[3], arm = a[2] - a[0]; if (r - l < arm * 1.7 || m - t < arm * 1.7 || mx < l - 2 || mx > r + 2 || my < t - 2 || my > m + 2 || Math.Abs(arm - (b[2] - b[0])) > 3) continue;
            if (!(side == 0 ? has(at[1], r, t, true, false) || has(at[2], l, m, false, true) : has(at[0], l, t, false, false) || has(at[3], r, m, true, true))) continue;
            if (best == null || (r - l) * (m - t) < best.W * best.H) best = new Box { X = l, Y = t, W = r - l, H = m - t };
        }
        return best;
    }
}
