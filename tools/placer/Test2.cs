// A model of the game's screen for Finder: terrain, shimmering ghosts, selection corners, the hand, reach and a picture that lags the mouse.
// Run: mono Test2.exe terrain.png blueprint.txt ...
using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;

class Sim : IGame {
    public int W { get { return 1280; } } public int H { get { return 900; } }
    readonly Blueprint bp; readonly double z, px, py; readonly Bitmap ground; readonly int[] soil; readonly Random rnd = new Random(3); readonly HashSet<string> none;
    public bool Live; public int Lag = 40, Opened; public double Dirty; public HashSet<int> Built = new HashSet<int>(); public int Wrong; public long T; int mx, my; Ent hand; bool first; readonly Dictionary<string, int[]> tex = new Dictionary<string, int[]>();
    readonly Queue<Tuple<long, int, int, Ent>> past = new Queue<Tuple<long, int, int, Ent>>(); int sx, sy; Ent sh;
    public Sim(Blueprint b, double zoom, double x, double y, Bitmap g, bool clearFirst, HashSet<string> missing) {
        bp = b; z = zoom; px = x; py = y; first = clearFirst; none = missing; soil = new int[W * H];
        for (int j = 0; j < H; j++) for (int i = 0; i < W; i++) soil[j * W + i] = g.GetPixel(i % g.Width, j % g.Height).ToArgb();
    }
    int At(int x, int y) { double tx = (x - W / 2) / z + px, ty = (y - H / 2) / z + py; for (int i = 0; i < bp.Ents.Count; i++) { var e = bp.Ents[i]; double m = e.W == 1 ? 0.45 : e.W / 2; if (Math.Abs(e.X - tx) < (e.W == 1 ? 0.45 : e.W / 2) && Math.Abs(e.Y - ty) < (e.H == 1 ? 0.45 : e.H / 2)) return i; } return -1; }
    int[] Tex(Ent e) { string k = e.Name + e.Dir; int[] t; if (!tex.TryGetValue(k, out t)) { t = new int[32 * 32]; var r = new Random(k.GetHashCode()); int c = 60 + r.Next(120); for (int i = 0; i < t.Length; i++) t[i] = i % 32 % 4 == 0 || i / 32 % 4 == 0 ? (i % 32 > 0 ? t[i - 1] : c) : Math.Max(10, Math.Min(250, c + r.Next(-70, 70))); for (int i = 0; i < 1024; i++) t[i] = t[(i / 32 / 4 * 4) * 32 + i % 32 / 4 * 4 + 1 < 1024 ? (i / 32 / 4 * 4 + 1) * 32 + i % 32 / 4 * 4 + 1 : i]; tex[k] = t; } return t; }
    static int Mix(int a, int r, int g, int b, double k) { return (int)((a >> 16 & 255) * (1 - k) + r * k) << 16 | (int)((a >> 8 & 255) * (1 - k) + g * k) << 8 | (int)((a & 255) * (1 - k) + b * k); }
    void Late() { while (past.Count > 0 && past.Peek().Item1 <= T - Lag) { var q = past.Dequeue(); sx = q.Item2; sy = q.Item3; sh = q.Item4; } }   // the screen is 40 ms behind
    void Note() { past.Enqueue(Tuple.Create(T, mx, my, hand)); }
    public Pic Grab(int x, int y, int w, int h) {
        if (!Live) T += 12; Late(); int x1 = Math.Min(W, x + w), y1 = Math.Min(H, y + h); x = Math.Max(0, x); y = Math.Max(0, y); w = x1 - x; h = y1 - y;
        var p = new Pic { X = x, Y = y, W = w, H = h, P = new int[w * h] };
        for (int j = 0; j < h; j++) Array.Copy(soil, (y + j) * W + x, p.P, j * w, w);
        int sel = sh == null ? At(sx, sy) : -1;
        for (int i = 0; i < bp.Ents.Count; i++) Draw(p, bp.Ents[i], bp.Ents[i].X, bp.Ents[i].Y, Built.Contains(i) ? 1 : 0, i == sel);
        if (sh != null) { Func<double, double, double> snap = (v, s) => s % 2 == 1 ? Math.Floor(v) + 0.5 : Math.Round(v); Draw(p, sh, snap((sx - W / 2) / z + px, sh.W), snap((sy - H / 2) / z + py, sh.H), 2, false); }
        return p;
    }
    void Draw(Pic p, Ent e, double ex, double ey, int kind, bool sel) {
        double l = (ex - px - e.W / 2) * z + W / 2, t = (ey - py - e.H / 2) * z + H / 2, w = e.W * z, h = e.H * z; var tx = Tex(e); if (l > p.X + p.W || t > p.Y + p.H || l + w < p.X || t + h < p.Y) return;
        for (int y = Math.Max(p.Y, (int)t); y < Math.Min(p.Y + p.H, t + h); y++) {
            double wob = Math.Sin(y * 0.4 + T * 0.004 + ex) > 0.97 ? 1.5 : 0;
            for (int x = Math.Max(p.X, (int)l); x < Math.Min(p.X + p.W, l + w); x++) {
                double u = (x - l) / w, v = (y - t) / h; int q = (y - p.Y) * p.W + x - p.X;
                int c = tx[Math.Max(0, Math.Min(31, (int)(v * 32))) * 32 + Math.Max(0, Math.Min(31, (int)(u * 32)))]; bool rim = e.W == 1 && (u < 0.06 || u > 0.94);
                if (kind == 0 && wob > 0) c = Math.Min(255, c * 14 / 10);
                if (sel && kind == 0) c = Math.Min(255, c + 70);   // the one under the mouse lights up
                if (!rim) p.P[q] = kind == 0 ? Mix(p.P[q], c / 4, 30 + c * 6 / 10, 60 + c * 7 / 10, 0.63) : kind == 1 ? Mix(0, c, c * 9 / 10, c * 7 / 10, 1) : Mix(p.P[q], c / 4, 60 + c * 7 / 10, c / 4, 0.8);
                if (sel) { double a = Math.Min(x - l, l + w - x), b = Math.Min(y - t, t + h - y), n = Math.Max(5, z * 0.25); if (a < n && b < n && Math.Min(a, b) < Math.Max(2, z * 0.07)) p.P[q] = 255 << 16 | 190 << 8 | 60; }
            }
        }
    }
    long moved; int ox, oy; public void Move(int x, int y) { if (x == mx && y == my) return; if (T - moved >= 33) { ox = mx; oy = my; } moved = T; mx = x; my = y; Note(); }
    void Seen(out int x, out int y) { bool old = !Live && T - moved < 33; x = old ? ox : mx; y = old ? oy : my; }   // the game notices the mouse a frame later
    bool Player(Ent e) { return Math.Abs(e.X - px) < e.W / 2 + 0.3 && Math.Abs(e.Y - py) < e.H / 2 + 0.3; }
    public void Wait(int ms) { T += ms; } public void Escape() { } public void Say(string s) { } public long Now { get { return T; } }
    public void Key() { int kx, ky; Seen(out kx, out ky); if (!Live) T += 25; int i = At(kx, ky); hand = hand != null && (first || i < 0) ? null : i < 0 ? (Math.Abs(kx - W / 2) < Dirty * z && Math.Abs(ky - H / 2) < Dirty * z ? new Ent { Name = "landfill" } : null) : none.Contains(bp.Ents[i].Name) ? null : bp.Ents[i]; Note(); }
    public void Click() {
        if (!Live) T += 25; int i = At(mx, my); if (hand == null || i < 0) { Wrong++; Opened++; return; } var e = bp.Ents[i]; if (Built.Contains(i)) return; if (Player(e)) { Wrong++; return; }
        double tx = (mx - W / 2) / z + px, ty = (my - H / 2) / z + py; if (Math.Pow(e.X - px, 2) + Math.Pow(e.Y - py, 2) > 100) return;
        if (hand.Name == e.Name && hand.Dir == e.Dir && Math.Abs(tx - e.X) < 0.5 && Math.Abs(ty - e.Y) < 0.5) Built.Add(i); else Wrong++;
    }
    public int InReach() { return bp.Ents.Count(e => Math.Pow(e.X - px, 2) + Math.Pow(e.Y - py, 2) <= 100 && !none.Contains(e.Name) && Shown(e) && !(Math.Abs(e.X - px) < e.W / 2 + 0.55 && Math.Abs(e.Y - py) < e.H / 2 + 0.55)); }
    bool Shown(Ent e) { double x = (e.X - px) * z + W / 2, y = (e.Y - py) * z + H / 2; return x > 4 && y > 4 && x < W - 4 && y < H - 4 && !(y > H * 0.88 && Math.Abs(x - W / 2) < W * 0.33) && !(x > W * 0.85 && y < H * 0.33); }
    public bool Free(bool on) { return on ? At(W / 2, H / 2) >= 0 && InReach() > 40 : !bp.Ents.Any(e => Math.Abs(e.X - px) < e.W / 2 + 0.3 && Math.Abs(e.Y - py) < e.H / 2 + 0.3) && InReach() > 40; }
}
static class Test2 {
    static int Main(string[] a) {
        bool bad = false; var ground = new Bitmap(a[0]);
        foreach (var f in a.Skip(1)) { var bp = Blueprint.Parse(File.ReadAllText(f))[0]; int k = 0; var known = new List<Template>();
            for (int n = 0; n < 400 && k < 4; n++) { var r = new Random(n); double x = bp.Ents[r.Next(bp.Ents.Count)].X + r.NextDouble() * 6 - 3, y = bp.Ents[r.Next(bp.Ents.Count)].Y + r.NextDouble() * 6 - 3; double z = k == 2 ? 24.3 : 32; var miss = new HashSet<string>(k == 1 ? new[] { bp.Ents.GroupBy(e => e.Name).OrderByDescending(q => q.Count()).ElementAt(1).Key } : new string[0]);
                var s = new Sim(bp, z, x, y, ground, k != 1, miss); if (!s.Free(k == 3)) continue; k++; if (k == 3) known = new List<Template>();
                s.Lag = k * 30; s.Dirty = k == 2 ? 0 : 1.2; var fi = new Finder(s, 25, known); string m = fi.Run(); int want = s.InReach(); bool ok = s.Built.Count >= want * 0.95 && s.Wrong == 0; bad |= !ok;
                Console.WriteLine((ok ? "ok   " : "FAIL ") + Path.GetFileName(f) + " zoom " + z + ": " + s.Built.Count + " of " + want + ", wrong " + s.Wrong + ", measured " + fi.Measured + ", " + s.T / 1000 + " s, tile " + fi.Found.ToString("0.0") + ". " + m); } }
        return bad ? 1 : 0;
    }
}
