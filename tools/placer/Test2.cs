// A model of the game's screen for Finder: terrain, shimmering ghosts, selection corners, the hand, reach and a picture that lags the mouse.
// Run: mono Test2.exe terrain.png blueprint.txt ...
using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;

class Sim : IGame {
    public int W { get { return 1280; } } public int H { get { return 900; } }
    readonly Blueprint bp; public readonly double z; readonly Bitmap ground; readonly int[] soil; readonly int gw, gh; readonly HashSet<string> none;
    public bool Live; public int Lag = 40, Opened, Clicks; public double Dirty; public static int Rough = Environment.GetEnvironmentVariable("ROUGH") != null ? 1 : 0;   // the corners are not exactly where the building ends
    public HashSet<int> Built = new HashSet<int>(); public int Wrong, Hits; public long T, End = long.MaxValue; int mx, my; Ent hand; bool turned, down; readonly bool first;
    public double px, py, qx, qy; public long From, To; public double Dx, Dy;   // where the player is (in the game, and on the screen), and when and how fast they walk
    readonly Dictionary<string, int[]> tex = new Dictionary<string, int[]>(); public readonly double x0, y0; readonly Dictionary<long, int> at = new Dictionary<long, int>(); public Dictionary<int, long> When = new Dictionary<int, long>();
    readonly Queue<Tuple<long, int, int, Ent, bool>> past = new Queue<Tuple<long, int, int, Ent, bool>>(); int sx, sy; Ent sh; bool st; long pressed = -99; public string Log = "";
    public Sim(Blueprint b, double zoom, double x, double y, Bitmap g, bool clearFirst, HashSet<string> missing) {
        bp = b; z = zoom; px = qx = x0 = x; py = qy = y0 = y; first = clearFirst; none = missing; ground = g; gw = g.Width; gh = g.Height; soil = new int[gw * gh];
        for (int j = 0; j < gh; j++) for (int i = 0; i < gw; i++) soil[j * gw + i] = g.GetPixel(i, j).ToArgb();
        for (int i = 0; i < b.Ents.Count; i++) { var e = b.Ents[i]; for (double v = e.Y - e.H / 2 + 0.5; v < e.Y + e.H / 2; v++) for (double u = e.X - e.W / 2 + 0.5; u < e.X + e.W / 2; u++) at[((long)Math.Floor(u) << 32) ^ (uint)(int)Math.Floor(v)] = i; }
    }
    public HashSet<int> Old = new HashSet<int>();   // stood there before
    public void Busy(int seed) { var r = new Random(seed); for (int i = 0; i < bp.Ents.Count; i++) if (r.NextDouble() < 0.35) { Old.Add(i); Built.Add(i); When[i] = -9999; } }
    double Steps(long t) { t = t / 17 * 17; return Math.Max(0, Math.Min(t, To) - From) / 16.67 * 0.15; }   // the player moves once per frame
    void Go() { double s = Steps(T), q = Steps(T - Lag); px = x0 + Dx * s; py = y0 + Dy * s; qx = x0 + Dx * q; qy = y0 + Dy * q; }
    public int Walk() { Go(); return T >= From && T < To ? 1 : 0; }
    int At(double x, double y, double cx, double cy) {
        double tx = (x - W / 2) / z + cx, ty = (y - H / 2) / z + cy; int i; if (!at.TryGetValue(((long)Math.Floor(tx) << 32) ^ (uint)(int)Math.Floor(ty), out i)) return -1;
        var e = bp.Ents[i]; return Math.Abs(e.X - tx) < (e.W == 1 ? 0.45 : e.W / 2) && Math.Abs(e.Y - ty) < (e.H == 1 ? 0.45 : e.H / 2) ? i : -1;
    }
    int[] Tex(Ent e) { string k = e.Name + e.Dir + e.Kind; int[] t; if (!tex.TryGetValue(k, out t)) { t = new int[32 * 32]; int seed = 7; foreach (char ch in k) seed = seed * 31 + ch; var r = new Random(seed); int c = 60 + r.Next(120); for (int j = 0; j < 8; j++) for (int i = 0; i < 8; i++) { int v = Math.Max(10, Math.Min(250, c + r.Next(-70, 70))); for (int q = 0; q < 16; q++) t[(j * 4 + q / 4) * 32 + i * 4 + q % 4] = v; } tex[k] = t; } return t; }
    static int Mix(int a, int r, int g, int b, double k) { return (int)((a >> 16 & 255) * (1 - k) + r * k) << 16 | (int)((a >> 8 & 255) * (1 - k) + g * k) << 8 | (int)((a & 255) * (1 - k) + b * k); }
    void Late() { Go(); while (past.Count > 0 && past.Peek().Item1 <= T - Lag) { var q = past.Dequeue(); sx = q.Item2; sy = q.Item3; sh = q.Item4; st = q.Item5; } }   // the screen is behind
    void Note() { past.Enqueue(Tuple.Create(T, mx, my, hand, turned)); }
    public Pic Grab(int x, int y, int w, int h) {
        if (!Live) T += 8; Late(); int x1 = Math.Min(W, x + w), y1 = Math.Min(H, y + h); x = Math.Max(0, x); y = Math.Max(0, y); w = x1 - x; h = y1 - y;
        var p = new Pic { X = x, Y = y, W = w, H = h, P = new int[w * h] }; int ox = (int)Math.Floor(qx * z) + 100000 * gw, oy = (int)Math.Floor(qy * z) + 100000 * gh;
        for (int j = 0; j < h; j++) { int row = (y + j + oy) % gh * gw, c = (x + ox) % gw; for (int i = 0; i < w; i++) { p.P[j * w + i] = soil[row + c]; if (++c == gw) c = 0; } }
        int sel = sh == null ? At(sx, sy, qx, qy) : -1;
        for (int i = 0; i < bp.Ents.Count; i++) Draw(p, bp.Ents[i], bp.Ents[i].X, bp.Ents[i].Y, Built.Contains(i) && (T - When[i] >= Lag) ? 1 : 0, i == sel, false);
        if (sh != null) { Func<double, double, double> snap = (v, s) => s % 2 == 1 ? Math.Floor(v) + 0.5 : Math.Round(v); Draw(p, sh, snap((sx - W / 2) / z + qx, sh.W), snap((sy - H / 2) / z + qy, sh.H), 2, false, st); }
        return p;
    }
    void Draw(Pic p, Ent e, double ex, double ey, int kind, bool sel, bool flip) {
        double l = Math.Floor((ex - e.W / 2) * z) - Math.Floor(qx * z) + W / 2, t = Math.Floor((ey - e.H / 2) * z) - Math.Floor(qy * z) + H / 2, w = e.W * z, h = e.H * z; if (l > p.X + p.W || t > p.Y + p.H || l + w < p.X || t + h < p.Y) return; var tx = Tex(e); bool steel = kind == 1 && e.Name.Contains("inserter") && Old.Count > 0 && Old.Contains(bp.Ents.IndexOf(e)), moving = kind == 1 && e.Name.Contains("belt");
        for (int y = Math.Max(p.Y, (int)t); y < Math.Min(p.Y + p.H, t + h); y++) {
            bool line = kind == 0 && Math.Sin(y * 0.4 + T * 0.004 + ex) > 0.97;
            for (int x = Math.Max(p.X, (int)l); x < Math.Min(p.X + p.W, l + w); x++) {
                double u = (x - l) / w, v = (y - t) / h; int q = (y - p.Y) * p.W + x - p.X, a = Math.Max(0, Math.Min(31, (int)(v * 32))) * 32 + Math.Max(0, Math.Min(31, (int)(u * 32))), c = tx[flip ? 1023 - a : moving ? (a + (int)(T / 17) % 32 * 32) % 1024 : a]; bool rim = e.W == 1 && (u < 0.06 || u > 0.94);
                if (line) c = Math.Min(255, c * 14 / 10); if (sel && kind == 0) c = Math.Min(255, c + 70);   // the one under the mouse lights up
                if (!rim) p.P[q] = kind == 0 ? Mix(p.P[q], c / 4, 30 + c * 6 / 10, 60 + c * 7 / 10, 0.63) : kind == 1 && steel ? Mix(0, c / 2, c * 8 / 10, Math.Min(255, c + 30), 1) : kind == 1 ? Mix(0, c, c * 9 / 10, c * 7 / 10, 1) : Mix(p.P[q], c / 4, 60 + c * 7 / 10, c / 4, 0.8);
                if (sel) { double m = Math.Min(x - l - Rough * (int)(Math.Abs(ex * 7 + ey) % 3), l + w - x - Rough * (int)(Math.Abs(ex + ey * 5) % 3)), b = Math.Min(y - t - Rough * (int)(Math.Abs(ex * 3 + ey) % 3), t + h - y), n = Math.Max(5, z * 0.33); if (m >= 0 && m < n && b >= 0 && b < n && Math.Min(m, b) < Math.Max(3, z * 0.12)) p.P[q] = 253 << 16 | 222 << 8; }
            }
        }
    }
    long moved; int ox, oy; public void Move(int x, int y) { if (x == mx && y == my) return; if (T - moved >= 33) { ox = mx; oy = my; } moved = T; mx = x; my = y; Note(); }
    void Seen(out int x, out int y) { bool old = !Live && T - moved < 33 && Math.Abs(ox - mx) + Math.Abs(oy - my) > 12; x = old ? ox : mx; y = old ? oy : my; }   // the game notices the mouse a frame later
    bool Player(Ent e) { return Math.Abs(e.X - px) < e.W / 2 + 0.3 && Math.Abs(e.Y - py) < e.H / 2 + 0.3; }
    public void Escape() { } public void Say(string s) { Log = s; } public long Now { get { return T; } } public bool Free() { return true; } public void Release() { down = false; }
    public void Wait(int ms) { T += ms; if (T > End) throw new StopException(""); Go(); }
    public void Key() { Go(); int kx, ky; Seen(out kx, out ky); if (!Live) T += 25; int i = At(kx, ky, px, py); turned = false; hand = hand != null && (first || i < 0) ? null : i < 0 ? (Math.Abs(kx - W / 2) < Dirty * z && Math.Abs(ky - H / 2) < Dirty * z ? new Ent { Name = "landfill" } : null) : none.Contains(bp.Ents[i].Name) ? null : bp.Ents[i]; Note(); }
    public string Peek() { int i = At(mx, my, px, py); return " hand " + (hand == null ? "-" : hand.Name + hand.Dir) + (turned ? " turned" : "") + " over " + (i < 0 ? "-" : bp.Ents[i].Name + bp.Ents[i].Dir) + " at " + ((mx - W / 2) / z + px).ToString("0.00") + "," + ((my - H / 2) / z + py).ToString("0.00"); }
    void Bad(string s) { if (Finder.Trace != null) Finder.Trace("WRONG " + s); }
    public void Click() { Press(mx, my); Release(); }
    public void Press(int x, int y) {
        mx = x; my = y; Go(); Clicks++; Note(); if (T - pressed < 12) return; pressed = T;   // two clicks in one frame: one is lost
        int i = At(mx, my, px, py); if (i >= 0 && Old.Contains(i)) { Hits++; return; } if (i < 0) { Wrong++; Bad("nothing there" + Peek()); return; } if (hand == null) { Opened++; return; } var e = bp.Ents[i]; if (Built.Contains(i)) return;
        double tx = (mx - W / 2) / z + px, ty = (my - H / 2) / z + py; if (Math.Pow(e.X - px, 2) + Math.Pow(e.Y - py, 2) > 100) return; if (Player(e)) { Wrong++; Bad("player"); return; }
        if (hand.Name == e.Name && hand.Dir == e.Dir && hand.Kind == e.Kind && !turned && Math.Abs(tx - e.X) < 0.5 && Math.Abs(ty - e.Y) < 0.5) { Built.Add(i); When[i] = T; if (e.Under) turned = true; Note(); } else { Wrong++; Bad(e.Name + e.Dir + " " + e.X + "," + e.Y + " hand " + hand.Name + hand.Dir + (turned ? " turned" : "") + " off " + (tx - e.X).ToString("0.00") + "," + (ty - e.Y).ToString("0.00")); }
    }
    // ghosts that were within reach for at least half a second while the player walked from..to
    public List<int> InReach() {
        var l = new List<int>(); double s = Steps(Math.Min(T, To)); for (int i = 0; i < bp.Ents.Count; i++) { var e = bp.Ents[i]; if (none.Contains(e.Name) || Old.Contains(i)) continue; int n = 0; bool near = false; for (double k = 0; k <= s + 0.01; k += 0.5) { double x = x0 + Dx * k, y = y0 + Dy * k, a = (e.X - x) * z + W / 2, b = (e.Y - y) * z + H / 2;
                if (Math.Pow(e.X - x, 2) + Math.Pow(e.Y - y, 2) < 90 && a > 24 && b > 24 && a < W - 24 && b < H - 24 && !(b > H * 0.88 && Math.Abs(a - W / 2) < W * 0.33) && !(a > W * 0.85 && b < H * 0.33)) n++; if (Math.Abs(e.X - x) < e.W / 2 + 0.6 && Math.Abs(e.Y - y) < e.H / 2 + 0.6) near = k > s - 2; }
            if (!near && (s == 0 ? n > 0 : n >= 9)) l.Add(i); } return l;
    }
    public bool Free(bool on) { return InReach().Count > 40 && (on ? At(W / 2, H / 2, px, py) >= 0 : !bp.Ents.Any(e => Math.Abs(e.X - px) < e.W / 2 + 0.3 && Math.Abs(e.Y - py) < e.H / 2 + 0.3)); }
}
static class Test2 {
    static int Main(string[] a) {
        if (a[0] == "corners") { var m = new Bitmap(a[1]); int x = int.Parse(a[2]), y = int.Parse(a[3]); var p = new Pic { X = x - 300, Y = y - 300, W = 600, H = 600, P = new int[360000] }; for (int j = 0; j < 600; j++) for (int i = 0; i < 600; i++) p.P[j * 600 + i] = m.GetPixel(x - 300 + i, y - 300 + j).ToArgb(); Console.WriteLine(Finder.Seen(p, x, y)); return 0; }
        bool bad = false; if (Environment.GetEnvironmentVariable("TRACE") != null) Finder.Trace = x => Console.WriteLine("    " + x); var ground = new Bitmap(a[0]);
        foreach (var f in a.Skip(1)) {
            var bp = Blueprint.Parse(File.ReadAllText(f))[0]; var known = new List<Template>(); int n = 0;
            foreach (string what in new[] { "first time", "second place", "walking", "walking back", "item missing", "other zoom" }) {
                if (Environment.GetEnvironmentVariable("SKIP") != null && what.StartsWith("walk")) { n += 2; continue; }
                Sim s; var miss = new HashSet<string>(what == "item missing" ? new[] { bp.Ents.GroupBy(e => e.Name).OrderByDescending(q => q.Count()).ElementAt(1).Key } : new string[0]); bool walk = what.StartsWith("walk");
                for (; ; n++) { var r = new Random(n); s = new Sim(bp, what == "other zoom" ? 24.3 : 32, bp.Ents[r.Next(bp.Ents.Count)].X + r.NextDouble() * 6 - 3, bp.Ents[r.Next(bp.Ents.Count)].Y + r.NextDouble() * 6 - 3, ground, what != "item missing", miss); if (s.Free(what == "second place")) break; } n++;
                if (Environment.GetEnvironmentVariable("BUSY") != null) s.Busy(n); s.Lag = what == "other zoom" ? 90 : 60; s.Dirty = walk ? 0 : 1.2; if (walk) { s.From = 2000; s.To = 6000; s.Dx = what == "walking" ? 1 : -0.7; s.Dy = what == "walking" ? 0 : 0.7; } s.End = what == "first time" || what == "other zoom" ? 45000 : walk ? 9000 : 30000;
                Finder.Cam = () => " real " + ((s.qx - s.x0) * s.z).ToString("0.0") + "," + ((s.qy - s.y0) * s.z).ToString("0.0"); Finder.Peek = () => s.Peek(); var clock = System.Diagnostics.Stopwatch.StartNew(); var fi = new Finder(s, 34, known); string m = ""; try { fi.Live(); } catch (StopException e) { m = e.Message; }
                var want = s.InReach(); int got = want.Count(s.Built.Contains); var order = s.When.Where(q => want.Contains(q.Key) && q.Value >= 0).Select(q => q.Value).OrderBy(q => q).ToList(); long done = order.Count == 0 ? 0 : order[(int)(order.Count * 0.95)];
                bool ok = got >= want.Count * (walk ? 0.6 : 0.95) && s.Wrong <= (walk ? 2 : 0); bad |= !ok;
                Console.WriteLine((ok ? "ok   " : "FAIL ") + Path.GetFileName(f) + ", " + what + ": " + got + " of " + want.Count + " (" + s.Built.Count + " in all), 95% after " + done / 1000.0 + " s, clicks " + s.Clicks + ", wrong " + s.Wrong + ", empty " + s.Opened + ", on old " + s.Hits + ", learned " + fi.Learned + ", tile " + fi.Found.ToString("0.0") + ", real " + clock.ElapsedMilliseconds / 1000 + " s. " + m + s.Log);
            }
        }
        return bad ? 1 : 0;
    }
}
