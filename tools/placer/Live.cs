// Keeps watching the screen around the character and builds every ghost it knows, one per frame, also while the player walks.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;

public class WalkedException : Exception { }

public partial class Finder {
    class Entry { public int[] Before; public int X, Y; public Template T; public bool Sure, Clicked; public long When, Again; public int Tries; }
    class Cell { public Entry E; public long Next; public bool Unknown; public Template Ban; }
    readonly Dictionary<long, Cell> cells = new Dictionary<long, Cell>(); readonly List<Entry> all = new List<Entry>();
    double camX, camY, vx, vy, gx, gy;   // a fixed point of the ground is at (point - cam) on the screen; gx, gy: where tiles start on the ground
    readonly List<double[]> path = new List<double[]>(); readonly List<double[]> mice = new List<double[]>();
    Kind hand; bool full, learning, spot; long still, turned, acted; int keys, badRow, pace = 1, goodRow, windows; double due;
    public int Learned; public long Time { get { return g.Now; } }
    public static Action<string> Trace;
    public static Func<string> Peek, Cam; public static Action<Pic, string> Shot; Kind suspect; int shots;
    void Keep(Pic p, string s) { if (Shot != null && shots++ < 60) Shot(p, shots.ToString("00") + " " + s); }
    void Note(string s) { if (Trace != null) Trace(g.Now + " " + s); }
    static long Key(int x, int y) { return ((long)x << 32) ^ (uint)y; }

    void Pause(int ms) { long end = g.Now + ms; while (true) { Keys(); if (learning && keys != 0) throw new WalkedException(); int left = (int)(end - g.Now); if (left <= 0) return; g.Wait(Math.Min(left, 17)); } }
    void Keys() { int k = g.Walk(); if (k != keys) { keys = k; turned = g.Now; still = g.Now; } }

    public void Live() {
        still = turned = acted = g.Now; g.Say("Looking for ghosts...");
        while (true) {
            try {
                if (g.Now - acted > 60000) throw new StopException("Stopped after a minute without ghosts.");
                if (!grid) { learning = false; Keys(); if (keys == 0 && g.Now - still > 300) { learning = true; if (!Start()) { learning = false; while (!g.Free()) Pause(50); Pause(500); } learning = false; } else Pause(40); continue; }
                Watch(); if (busy) { busy = !g.Free(); Pause(17); continue; }
                if (Act()) { acted = g.Now; g.Say("Building..."); continue; }
                g.Release();
                if (keys == 0 && g.Now - still > 300 && Math.Abs(vx) + Math.Abs(vy) < 0.005 && Learn()) { acted = g.Now; continue; }
                if (full && g.Now - acted > 150) { Let(); hand = null; }
                if (g.Now - acted > 200) { busy = !g.Free(); g.Say(all.Any(e => e.T.K != null && e.T.K.Hand == null) ? "Nothing left here that you carry. Walk on, or press F8 to stop." : "Nothing left within reach. Walk on, or press F8 to stop."); }
                Pause(17);
            } catch (WalkedException) { Note("walked"); learning = false; g.Release(); hand = null; if (unsure) { unsure = spot = false; full = true; } }
        }
    }

    bool unsure; readonly HashSet<long> bad = new HashSet<long>();   // places that look like a ghost but are not
    void Empty() { if (spot && !full) return; if (spot) { Let(); Pause(20); } else { unsure = true; Spot(); unsure = false; spot = true; } full = false; hand = null; }
    // The first look: known kinds tell where tiles start; without them, a few ghosts are measured.
    bool Start() {
        pic = g.Grab(0, 0, g.W, g.H); var sum = Sums(pic); var seeds = new List<int>();
        for (int y = 6; y < g.H; y += 5) for (int x = 6; x < g.W; x += 5) if (!Covered(x, y) && Density(pic, sum, x, y, 4) > 0.6) seeds.Add(y * g.W + x);
        seeds = seeds.OrderBy(s => Math.Pow(s % g.W - cx, 2) + Math.Pow(s / g.W - cy, 2)).ToList(); if (seeds.Count == 0) return false;
        camX = camY = vx = vy = 0; prevPic = null; path.Clear(); frame0 = null; cells.Clear(); bad.Clear(); all.Clear(); best0.Clear(); fitA = fitB = 0;
        if (!Recall(seeds)) {
            boxes.Clear(); grid = false; Empty(); g.Move(cx, cy); Pause(look); pic = g.Grab(0, 0, g.W, g.H); Calibrate(seeds, Sums(pic)); if (!grid) { g.Say("No ghosts that I can pick near you."); return false; }
        }
        gx = ox; gy = oy; Note("grid " + tile.ToString("0.000") + " " + ox.ToString("0.0") + "," + oy.ToString("0.0")); g.Say("Building..."); return true;
    }
    bool Recall(List<int> seeds) {
        foreach (var set in known.GroupBy(t => Math.Round(t.Tile, 1)).OrderByDescending(s => s.Count()).Take(4)) {
            var found = new List<double[]>(); var used = new List<int>();
            foreach (int s in seeds) {
                int x = s % g.W, y = s / g.W; if (used.Any(u => Math.Abs(u % g.W - x) + Math.Abs(u / g.W - y) < set.Key * 1.5)) continue; used.Add(s); if (used.Count > 24 || found.Count > 5) break;
                double best = 0.78, bx = 0, by = 0;
                foreach (var t in set) {
                    int sh = Math.Max(1, Math.Min(t.W, t.H) / 16), mx = 0, my = 0; double top = 0.4;
                    for (int j = 0; j < t.H; j += sh) for (int i = 0; i < t.W; i += sh) { double v = t.Like(pic, x - i, y - j); if (v > top) { top = v; mx = x - i; my = y - j; } }
                    if (top <= 0.4) continue;
                    int cxx = mx, cyy = my; for (int j = -sh; j <= sh; j++) for (int i = -sh; i <= sh; i++) { double v = t.Like(pic, cxx + i, cyy + j); if (v > top) { top = v; mx = cxx + i; my = cyy + j; } }
                    if (top > best) { best = top; bx = mx + (t.W - t.NW * t.Tile) / 2; by = my + (t.H - t.NH * t.Tile) / 2; }
                }
                if (best > 0.78) found.Add(new[] { bx, by });
            }
            double z = set.First().Tile;
            foreach (var a in found) {
                var near = found.Where(b => Off(b[0] - a[0], z) < 0.1 && Off(b[1] - a[1], z) < 0.1).ToList(); if (near.Count < Math.Max(2, found.Count * 0.6)) continue;
                tile = z; grid = true; ox = a[0]; oy = a[1]; timed = false; return true;
            }
        }
        return false;
    }
    static double Off(double d, double t) { d /= t; return Math.Abs(d - Math.Round(d)); }

    // --- following the ground ---
    Pic frame0; double cam0X, cam0Y; List<int[]> marks;
    void Track(Pic p, double t) {
        if (frame0 == null) { Anchor(p); path.Clear(); path.Add(new[] { t, camX, camY }); vx = vy = 0; return; }
        var prev = path[path.Count - 1]; double dt = t - prev[0], px = camX + vx * dt, py = camY + vy * dt, sh, sv; int votes = Shift(p, px, py, 12, 1, out sh, out sv);
        if (votes < Math.Max(3, marks.Count * 0.3)) { int v2; double a, b; v2 = Shift(p, camX, camY, 40, 1, out a, out b); if (v2 > votes) { votes = v2; sh = camX + a - px; sv = camY + b - py; } }
        if (votes < Math.Max(3, marks.Count * 0.22)) { Note("lost " + votes);  if (++lost > 12) { grid = false; frame0 = null; lost = 0; still = g.Now; } return; }
        lost = 0; camX = px + sh; camY = py + sv; if (Peek != null) Note("cam " + camX.ToString("0.0") + "," + camY.ToString("0.0") + " by " + sh.ToString("0.0") + "," + sv.ToString("0.0") + " votes " + votes + "/" + marks.Count + " v " + vx.ToString("0.00") + Cam()); path.Add(new[] { t, camX, camY }); while (path.Count > 2 && t - path[0][0] > 320) path.RemoveAt(0);
        // only the part of the path since the walking keys last changed counts
        var part = path.Where(q => q[0] > turned + raw).ToList(); if (part.Count < 2) part = path.Skip(path.Count - 2).ToList();
        double mt = part.Average(q => q[0]), mx = part.Average(q => q[1]), my = part.Average(q => q[2]), tt = part.Sum(q => (q[0] - mt) * (q[0] - mt)); vx = vy = 0;   // the straight line that fits best
        if (tt > 0) { vx = part.Sum(q => (q[0] - mt) * (q[1] - mx)) / tt; vy = part.Sum(q => (q[0] - mt) * (q[2] - my)) / tt; }
        if (keys == 0 && part.Count > 2 && part.Skip(part.Count - 3).All(q => Math.Abs(q[1] - camX) + Math.Abs(q[2] - camY) < 1)) vx = vy = 0;
        if (Math.Abs(vx) > 0.01 || Math.Abs(vy) > 0.01) still = g.Now; else vx = vy = 0;
        if (Math.Abs(camX - cam0X) + Math.Abs(camY - cam0Y) > 3 * tile || votes < marks.Count * 0.5) Anchor(p);
    }
    int lost; Pic prevPic; double prevX, prevY;
    void Anchor(Pic p) {
        var old = prevPic; int ox = (int)Math.Round(prevX - camX), oy = (int)Math.Round(prevY - camY);
        frame0 = p; cam0X = camX; cam0Y = camY; var l = new List<Tuple<double, int[]>>(); int step = Math.Max(40, p.W / 11);
        for (int y = p.Y + 20; y + 32 < p.Y + p.H - 20; y += step) for (int x = p.X + 20; x + 32 < p.X + p.W - 20; x += step) {
            if (Math.Abs(x + 16 - cx) < tile * 1.6 && Math.Abs(y + 16 - cy) < tile * 2) continue;
            if (old != null) { int off = 0; for (int j = 0; j < 32; j += 4) for (int i = 0; i < 32; i += 4) { int u = x + i - ox, v = y + j - oy; if (u >= old.X && v >= old.Y && u < old.X + old.W && v < old.Y + old.H && Diff(old.At(u, v), p.At(x + i, y + j)) > 40) off++; } if (off > 8) continue; }   // it moves by itself, such as a belt
            double s = 0, q = 0; int n = 0; for (int j = 0; j < 32; j += 4) for (int i = 0; i < 32; i += 4) { int v = p.At(x + i, y + j) >> 8 & 255; s += v; q += v * v; n++; }
            int blue = 0; for (int j = 0; j < 32; j += 4) for (int i = 0; i < 32; i += 4) if (Ghost(p.At(x + i, y + j))) blue++;
            l.Add(Tuple.Create((q / n - s * s / n / n) / (1 + blue), new[] { x, y }));
        }
        marks = l.OrderByDescending(a => a.Item1).Take(18).Select(a => a.Item2).ToList();
    }
    // By how much the ground is off from where it is expected: the answer that most marks agree on.
    int Shift(Pic p, double ex, double ey, int reach, int step, out double dx, out double dy) {
        var res = new List<int[]>(); int bx = (int)Math.Round(cam0X - ex), by = (int)Math.Round(cam0Y - ey);
        foreach (var m in marks) {
            int x0 = m[0] + bx, y0 = m[1] + by; if (x0 - reach < p.X || y0 - reach < p.Y || x0 + 32 + reach >= p.X + p.W || y0 + 32 + reach >= p.Y + p.H) continue;
            int best = 64 * 3 * 14, mx = 99, my = 0;
            for (int v = -reach; v <= reach; v += step) for (int u = -reach; u <= reach; u += step) {
                int sad = 0;
                for (int j = 0; j < 32 && sad < best; j += 4) { int a = (m[1] - frame0.Y + j) * frame0.W + m[0] - frame0.X, b = (y0 + v - p.Y + j) * p.W + x0 + u - p.X; for (int i = 0; i < 32; i += 4) { int c = frame0.P[a + i], e = p.P[b + i]; sad += Math.Abs((c & 255) - (e & 255)) + Math.Abs((c >> 8 & 255) - (e >> 8 & 255)) + Math.Abs((c >> 16 & 255) - (e >> 16 & 255)); } }
                if (sad < best) { best = sad; mx = u; my = v; }
            }
            if (mx != 99) res.Add(new[] { mx, my });
        }
        dx = dy = 0; int most = 0; var calm = res.Where(a => Math.Abs(a[0]) <= 1 && Math.Abs(a[1]) <= 1).ToList(); bool rest = keys == 0 && vx == 0 && vy == 0 && g.Now - turned > raw + 100; if (calm.Count >= Math.Max(3, res.Count * (rest ? 0.15 : 0.3))) res = calm;   // rows of the same building look the same one tile further
        foreach (var a in res) { var same = res.Where(b => Math.Abs(a[0] - b[0]) <= step && Math.Abs(a[1] - b[1]) <= step).ToList(); if (same.Count > most) { most = same.Count; dx = -same.Select(b => b[0]).OrderBy(b => b).ElementAt(same.Count / 2) - (cam0X - ex - bx); dy = -same.Select(b => b[1]).OrderBy(b => b).ElementAt(same.Count / 2) - (cam0Y - ey - by); } }
        dx = most == 0 ? 0 : dx; dy = most == 0 ? 0 : dy; return most;
    }
    // Where the ground will be when something done now reaches the game.
    void Ahead(out double x, out double y) { double t = path.Count == 0 ? 0 : g.Now - path[path.Count - 1][0] + raw; x = camX + vx * t; y = camY + vy * t; }

    // --- looking ---
    Pic now; int[] sums;
    long prevT;
    void Ground() {   // looks at the screen and finds how far the ground has moved
        Keys(); int r = (int)(12.5 * tile), x0 = Math.Max(0, cx - r), y0 = Math.Max(0, cy - r), x1 = Math.Min(g.W, cx + r), y1 = Math.Min(g.H, cy + r);
        double t = g.Now; now = g.Grab(x0, y0, x1 - x0, y1 - y0); t = (t + g.Now) / 2; Track(now, t); if (prevPic == null || g.Now - prevT > 60) { prevPic = now; prevX = camX; prevY = camY; prevT = g.Now; }
    }
    void Watch() {
        Ground(); if (!grid) return; int x0 = now.X, y0 = now.Y, x1 = x0 + now.W, y1 = y0 + now.H; sums = Sums(now);
        mice.RemoveAll(m => g.Now - m[0] > raw + 120 && m != mice[mice.Count - 1]);
        foreach (var e in all.ToList()) {
            double ex = gx + e.X * tile - camX, ey = gy + e.Y * tile - camY, w = e.T.NW * tile, h = e.T.NH * tile, d = Math.Max(Math.Abs(ex + w / 2 - cx), Math.Abs(ey + h / 2 - cy));
            if (d > 14 * tile) { Drop(e); continue; }
            if (e.Clicked && g.Now - e.When > 2500) { e.Clicked = false; e.Again = g.Now + 20000; }
            if (ex < x0 || ey < y0 || ex + w > x1 || ey + h > y1 || (e.Clicked && g.Now - e.When < raw * 1.3 + 50) || Touched(e.X, e.Y, e.T.NW, e.T.NH)) continue;
            double blue = Share(ex, ey, w, h); bool gone = blue < e.T.Share * 0.45 || (e.Clicked && LikeAt(e) < 0.5);   // some finished buildings are blue too
            if (gone) { if (e.Clicked) { Built++; badRow = 0; if (++goodRow > 25) { goodRow = 0; pace = Math.Max(1, pace - 1); } if (e.T.K != null) { e.T.K.Fails = 0; e.T.K.Good = true; wrongs = 0; } } Drop(e); }
            else if (e.Clicked) { Note("still there " + e.X + "," + e.Y + " share " + blue.ToString("0.00") + "/" + e.T.Share.ToString("0.00")); e.Clicked = false; if (e.T.K != null && !e.T.K.Good) { suspect = e.T.K; bad.Add(Key(e.X, e.Y)); } else badRow++; goodRow = 0; if (++e.Tries >= 3) { e.Tries = 0; e.Again = g.Now + 20000; if (e.T.K == null || e.T.K.Good) bad.Add(Key(e.X, e.Y)); } }
        }
        wide = vx == 0 && vy == 0 ? 6 : 0; int budget = 70; double ax = (cx + camX - gx) / tile, ay = (cy + camY - gy) / tile;
        for (int ty = (int)Math.Floor(ay - 11); ty <= ay + 11; ty++) for (int tx = (int)Math.Floor(ax - 11); tx <= ax + 11; tx++) {
            double sxx = gx + tx * tile - camX, syy = gy + ty * tile - camY; if (sxx < x0 || syy < y0 || sxx + tile > x1 || syy + tile > y1 || Covered(sxx + tile / 2, syy + tile / 2)) continue;
            Cell c; bool has = cells.TryGetValue(Key(tx, ty), out c); if ((has && (c.E != null || c.Next > g.Now)) || bad.Contains(Key(tx, ty))) continue;
            if (Share(sxx + tile * 0.15, syy + tile * 0.15, tile * 0.7, tile * 0.7) < 0.12) { if (has) cells.Remove(Key(tx, ty)); continue; }
            if (budget-- <= 0 || Touched(tx, ty, 1, 1)) continue;
            if (!has) cells[Key(tx, ty)] = c = new Cell();
            if (!Name(tx, ty, c.Ban)) { c.Unknown = true; c.Next = g.Now + 200; }
        }
    }
    double Share(double x, double y, double w, double h) {
        int a = Math.Max(0, (int)Math.Round(x) - now.X), b = Math.Max(0, (int)Math.Round(y) - now.Y), c = Math.Min(now.W, (int)Math.Round(x + w) - now.X), d = Math.Min(now.H, (int)Math.Round(y + h) - now.Y), s = now.W + 1;
        return c <= a || d <= b ? 0 : (sums[d * s + c] - sums[b * s + c] - sums[d * s + a] + sums[b * s + a]) / (double)((c - a) * (d - b));
    }
    void Drop(Entry e) { all.Remove(e); for (int j = 0; j < e.T.NH; j++) for (int i = 0; i < e.T.NW; i++) { Cell c; if (cells.TryGetValue(Key(e.X + i, e.Y + j), out c) && c.E == e) cells.Remove(Key(e.X + i, e.Y + j)); } }
    // The building in the hand was drawn over these tiles a moment ago, so they can't be judged.
    bool Touched(int x, int y, int w, int h) {
        var q = hand ?? held; int n = q == null ? 1 : q.Look.NW, k = q == null ? 1 : q.Look.NH;
        for (int i = mice.Count - 1; i >= 0; i--) { var m = mice[i]; if (!full && i < mice.Count - 1) continue; if (m[1] > x - n / 2.0 - 0.3 && m[1] < x + w + n / 2.0 + 0.3 && m[2] > y - k / 2.0 - 0.3 && m[2] < y + h + k / 2.0 + 0.3 && (i == mice.Count - 1 ? full || g.Now - m[0] < raw + 120 : g.Now - m[0] < raw + 90)) return true; }
        return false;
    }
    readonly Dictionary<Template, double[]> best0 = new Dictionary<Template, double[]>(); double fitA, fitB; int wide;
    // Finds which known kind a ghost is.
    bool Name(int tx, int ty, Template ban) {
        Template best = null; double top = 0.68, second = 0; int bx = 0, by = 0, px = 0, py = 0; Kind first = null;
        foreach (var t in known) {
            if (Math.Abs(t.Tile - tile) > tile * 0.012 || (ban != null && t.K == ban.K)) continue; double mine = 0; int mx = 0, my = 0, qx = 0, qy = 0;
            for (int j = 0; j < t.NH; j++) for (int i = 0; i < t.NW; i++) {
                int x = (int)Math.Round(gx + (tx - i) * tile - camX + (t.NW * tile - t.W) / 2), y = (int)Math.Round(gy + (ty - j) * tile - camY + (t.NH * tile - t.H) / 2);
                double v = t.Like(now, x, y); if (v > mine) { mine = v; mx = tx - i; my = ty - j; qx = qy = 0; }
                if (v < 0.4) continue;
                for (int b = -1; b <= 1; b++) for (int a = -1; a <= 1; a++) if (a != 0 || b != 0) { v = t.Like(now, x + a, y + b); if (v > mine) { mine = v; mx = tx - i; my = ty - j; qx = a; qy = b; } }
            }
            if (mine > top) { if (best != null && t.K != first) second = Math.Max(second, top); top = mine; best = t; first = t.K; bx = mx; by = my; px = qx; py = qy; }
            else if (best == null || t.K != first) second = Math.Max(second, mine);
        }
        if (best == null && wide > 0) {   // perhaps the grid is a few pixels off here
            wide--;
            foreach (var t in known) {
                if (Math.Abs(t.Tile - tile) > tile * 0.012 || (ban != null && t.K == ban.K)) continue;
                for (int j = 0; j < t.NH; j++) for (int i = 0; i < t.NW; i++) {
                    int x = (int)Math.Round(gx + (tx - i) * tile - camX + (t.NW * tile - t.W) / 2), y = (int)Math.Round(gy + (ty - j) * tile - camY + (t.NH * tile - t.H) / 2), reach = Math.Max(3, (int)(tile * 0.12)), qx = 0, qy = 0; double mine = 0.3;
                    for (int b = -reach; b <= reach; b += 2) for (int a = -reach; a <= reach; a += 2) { double v = t.Like(now, x + a, y + b); if (v > mine) { mine = v; qx = a; qy = b; } }
                    if (mine <= 0.3) continue;
                    int kx = qx, ky = qy; for (int b = -1; b <= 1; b++) for (int a = -1; a <= 1; a++) { double v = t.Like(now, x + kx + a, y + ky + b); if (v > mine) { mine = v; qx = kx + a; qy = ky + b; } }
                    if (mine > top) { if (best != null && t.K != first) second = Math.Max(second, top); top = mine; best = t; first = t.K; bx = tx - i; by = ty - j; px = qx; py = qy; } else if (best == null || t.K != first) second = Math.Max(second, mine);
                }
            }
        }
        if (best == null) return false;
        for (int j = 0; j < best.NH; j++) for (int i = 0; i < best.NW; i++) { Cell c; if (cells.TryGetValue(Key(bx + i, by + j), out c) && c.E != null) return false; }
        var e = new Entry { X = bx, Y = by, T = best, Sure = top - second > 0.05 && top > 0.8 }; all.Add(e); if (!e.Sure) e.Before = Under(e);
        for (int j = 0; j < best.NH; j++) for (int i = 0; i < best.NW; i++) { Cell c; if (!cells.TryGetValue(Key(bx + i, by + j), out c)) cells[Key(bx + i, by + j)] = c = new Cell(); c.E = e; c.Unknown = false; }
        // Keep the grid on the ghosts. Two places where the same kind sits tell how wrong the size of a tile is.
        double[] z; if (!best0.TryGetValue(best, out z)) best0[best] = new[] { px + gx + bx * tile, (double)bx, py + gy + by * tile, by };
        else {
            double ux = bx - z[1], uy = by - z[3]; fitA += ux * (px + gx + bx * tile - z[0]) + uy * (py + gy + by * tile - z[2]); fitB += ux * ux + uy * uy;
            double size = fitA / fitB; if (fitB > 60 && Math.Abs(size - tile) < tile * 0.02 && Math.Abs(size - tile) > 0.004) {
                double mx = (cx + camX - gx) / tile, my = (cy + camY - gy) / tile; gx += mx * (tile - size); gy += my * (tile - size); foreach (var t in known) if (Math.Abs(t.Tile - tile) < tile * 0.012) t.Tile = size; Note("tile " + tile.ToString("0.000") + " is " + size.ToString("0.000")); tile = size;
            }
        }
        gx += px * 0.1; gy += py * 0.1; return true;
    }

    // --- building ---
    bool Act() {
        if (!grid) return false; Keys();
        foreach (var t in known.Where(t => t.K != null && t.K.Hand == null && t.K.Until < g.Now).ToList()) { known.Remove(t); foreach (var e in all.Where(e => e.T == t).ToList()) Drop(e); }   // look again at what was not carried
        if (suspect != null) {   // the first click with a new kind built nothing
            var k = suspect; suspect = null; hand = null; g.Release(); bool window = Grey(g.Grab(cx - 150, cy - 100, 300, 200)) > 0.5; Note("nothing built, window " + window);
            if (window) { g.Escape(); Pause(look); full = false; } if (window || ++k.Fails >= 2) { k.Fails = 0; k.Hand = null; k.Until = g.Now + 120000; Missing++; } return true;
        }
        if (badRow >= 4) {
            badRow = 0; g.Release(); pace = Math.Min(4, pace + 1); var k = hand; hand = null;
            if (Grey(g.Grab(cx - 150, cy - 100, 300, 200)) > 0.5) { g.Escape(); Pause(look); if (k != null) k.Until = g.Now + 15000; if (++windows >= 4) throw new StopException("Stopped: clicks open windows instead of building."); return true; }
            if (k != null && ++k.Fails >= 2) { k.Fails = 0; k.Until = g.Now + 15000; }
        }
        if (g.Now - turned < raw + 50) { g.Release(); Pause(17); return all.Any(Ready); }   // just started, stopped or turned: wait until the speed is known
        var ready = all.Where(Ready).ToList(); if (ready.Count == 0) return false;
        var mineNow = hand == null || hand.Flips ? new List<Entry>() : ready.Where(e => e.T.K == hand && e.Sure).ToList();
        if (mineNow.Count == 0) {
            var fast = ready.Where(e => e.Sure && !e.T.K.Flips).GroupBy(e => e.T.K).OrderByDescending(q => q.Count()).FirstOrDefault();
            var one = Order(fast != null ? fast.ToList() : ready)[0]; if (one.Sure) { if (Take(one)) Hit(one); return true; }
            // Not sure what it is: so this one is picked and checked on its own.
            var guess = one.T.K; if (!Take(one)) return true; bool right = HandLike(one, guess) > 0.9; Hit(one);
            if (!right) hand = null; else if (one.T.K == guess && known.Count < 400) { var t = new Template { W = one.T.W, H = one.T.H, NW = one.T.NW, NH = one.T.NH, Tile = tile, P = one.Before, K = guess }; t.Ready(); known.Add(t); Note("another look of T" + known.IndexOf(one.T)); }   // known for next time
            return true;
        }
        int open = all.Count(e => e.Clicked), n = Math.Min(4, (hand.Look.NW * hand.Look.NH > 1 ? 4 : 9) - open); var list = Order(mineNow);
        if (!hand.Good && open > 0) {   // look at the first one without the hand over it
            var c = all.First(q => q.Clicked); var far = list.OrderByDescending(q => Math.Abs(q.X - c.X) + Math.Abs(q.Y - c.Y)).First(); if (Math.Max(Math.Abs(far.X - c.X), Math.Abs(far.Y - c.Y)) < hand.Look.NW + hand.Look.NH) return false;
            Aim(far, false); Pause(17); return true;
        }
        if (!hand.Checked) {   // does the hand still hold it the same way round after one was built? Undergrounds turn.
            if (vx != 0 || vy != 0) { if (Take(list[0])) Hit(list[0]); return true; }
            var e = list[0]; Hold(e, (int)raw + 45); Watch(); if (!grid || !all.Contains(e)) return true; var had = Under(e);
            if (!Take(e)) return true; var fresh = Under(e); var k = e.T.K; var t = new Template { W = e.T.W, H = e.T.H, P = fresh }; t.Ready();
            double alike = t.Like(new Pic { W = t.W, H = t.H, P = had }, 0, 0); k.Checked = true; k.Flips = alike < 0.93; Note("alike " + alike.ToString("0.000")); Hit(e); return true;
        }
        if (!hand.Good) n = 1 - open; if (n <= 0) { Pause(10); return true; }
        foreach (var e in list.Take(n)) { Keys(); if (g.Now - turned < 50) break; if (Ready(e)) Hit(e); }
        return true;
    }
    bool Ready(Entry e) {
        if (e.Clicked || e.T.K == null || e.T.K.Hand == null || e.T.K.Until > g.Now || e.Again > g.Now) return false;
        double x, y; Middle(e, out x, out y); double w = e.T.NW * tile / 2, h = e.T.NH * tile / 2, dx = x - cx, dy = y - cy;
        if (Covered(x, y) || dx * dx + dy * dy > 92 * tile * tile) return false;
        for (int k = 0; k <= 3; k++) if (Math.Abs(dx - vx * 70 * k) < w + tile * 0.5 && Math.Abs(dy - vy * 70 * k) < h + tile * 0.5) return false;   // the player, and where they will be next
        return true;
    }
    void Middle(Entry e, out double x, out double y) { double a, b; Ahead(out a, out b); x = gx + (e.X + e.T.NW / 2.0) * tile - a; y = gy + (e.Y + e.T.NH / 2.0) * tile - b; }
    // Standing: a path of short hops. Walking: first what will soon be out of reach.
    List<Entry> Order(List<Entry> l) {
        double x, y; if (vx != 0 || vy != 0) return l.OrderBy(e => { Middle(e, out x, out y); return (x - cx) * vx + (y - cy) * vy; }).ToList();
        return l.OrderBy(e => e.Y).ThenBy(e => e.X).ToList();
    }
    Kind held;   // what the hand had last
    void Let() { g.Key(); full = false; if (mice.Count > 0) { var m = mice[mice.Count - 1]; mice.Add(new[] { (double)g.Now, m[1], m[2] }); } }
    void Aim(Entry e, bool press) {
        if (hand != null) held = hand;
        double x, y; Middle(e, out x, out y); if (press) g.Press((int)Math.Round(x), (int)Math.Round(y)); else g.Move((int)Math.Round(x), (int)Math.Round(y));
        mice.Add(new[] { (double)g.Now, e.X + e.T.NW / 2.0, e.Y + e.T.NH / 2.0 });
    }
    void Hit(Entry e) {
        if (due > g.Now) g.Wait((int)Math.Ceiling(due - g.Now)); Aim(e, true); full = true; Note("hit " + e.X + "," + e.Y + " v " + vx.ToString("0.000") + "," + vy.ToString("0.000") + " age " + (g.Now - path[path.Count - 1][0]).ToString("0"));
        e.Clicked = true; e.When = g.Now; due = Math.Max(due, g.Now - 4) + 16.7 * pace;
    }
    void Hold(Entry e, int ms) { g.Release(); long end = g.Now + ms; do {
            Aim(e, false); long s = g.Now; if (keys != 0 || vx != 0 || vy != 0 || s - turned < 400) Ground(); if (!grid) return; Pause((int)Math.Max(0, Math.Min(17 - (g.Now - s), end - g.Now))); } while (g.Now < end); }
    // Puts the item for this ghost in the hand, and makes sure that it is there.
    bool Take(Entry e) {
        var k = e.T.K; g.Release(); if (full) { Pause(17); Let(); Pause(17); } hand = null;
        for (int go = 0; go < 2; go++) {
            Hold(e, 40); if (g.Now - turned < raw + 50) return false; g.Key(); Hold(e, (int)raw + 40); Watch(); if (!grid || !all.Contains(e)) { full = true; return false; }
            Note("take " + e.X + "," + e.Y + " " + InHand(e) + " go " + go + " v " + vx.ToString("0.00")); if (InHand(e) && HandLike(e, k) < 0.75) { Misread(e); full = true; return false; }   // some other item: this ghost was taken for the wrong kind
            if (InHand(e)) { hand = k; full = true; return true; }
        }
        full = false; if (!e.Sure) { Misread(e); return false; } if (++k.Fails >= 2) { k.Until = g.Now + 15000; k.Fails = 0; Missing++; } return false;
    }
    void Misread(Entry e) { if (++wrongs >= 5) { Note("lost the grid"); wrongs = 0; grid = false; }
        Note("misread " + e.X + "," + e.Y + " like " + HandLike(e, e.T.K).ToString("0.00") + " T" + known.IndexOf(e.T) + " " + e.T.W + "x" + e.T.H + " K" + known.FindIndex(t => t.K == e.T.K) + (Peek == null ? "" : Peek())); int x = e.X, y = e.Y; Drop(e); cells[Key(x, y)] = new Cell { Unknown = true, Next = g.Now + 400, Ban = e.T }; }
    public int Missing; bool busy; int wrongs;
    void Corner(Entry e, out int x, out int y) { x = (int)Math.Round(gx + e.X * tile - camX + (e.T.NW * tile - e.T.W) / 2); y = (int)Math.Round(gy + e.Y * tile - camY + (e.T.NH * tile - e.T.H) / 2); }
    int[] Under(Entry e) { int x, y; Corner(e, out x, out y); return Cut(now, new Box { X = x, Y = y, W = e.T.W, H = e.T.H }); }
    double LikeAt(Entry e) { int x, y; Corner(e, out x, out y); double m = 0; for (int b = -1; b <= 1; b++) for (int a = -1; a <= 1; a++) m = Math.Max(m, e.T.Like(now, x + a, y + b)); return m; }
    bool InHand(Entry e) {
        int x, y; Corner(e, out x, out y); var k = e.T.K; long hover = long.MaxValue, held = long.MaxValue;
        for (int b = -1; b <= 1; b++) for (int a = -1; a <= 1; a++) {
            var c = Cut(now, new Box { X = x + a, Y = y + b, W = e.T.W, H = e.T.H }); long s = 0, h = 0; for (int i = 0; i < c.Length; i += 2) { s += Diff(c[i], k.Hover[i]); h += Diff(c[i], k.Hand[i]); }
            hover = Math.Min(hover, s); held = Math.Min(held, h);
        }
        return held < hover;
    }
    double HandLike(Entry e, Kind hand) { int x, y; Corner(e, out x, out y); double m = 0; for (int b = -1; b <= 1; b++) for (int a = -1; a <= 1; a++) m = Math.Max(m, hand.Look.Like(now, x + a, y + b)); return m; }

    // --- learning a new kind, while the player stands still ---
    int dull;
    bool Learn() {
        double ax = (cx + camX - gx) / tile, ay = (cy + camY - gy) / tile; long bestKey = 0; double near = 9.3 * 9.3; int tx = 0, ty = 0; Cell cell = null;
        foreach (var q in cells) if (q.Value.Unknown && q.Value.E == null && !bad.Contains(q.Key) && q.Value.Next < g.Now + 1000) { int x = (int)(q.Key >> 32), y = (int)(uint)q.Key; double d = (x + 0.5 - ax) * (x + 0.5 - ax) + (y + 0.5 - ay) * (y + 0.5 - ay); if (d < near) { near = d; bestKey = q.Key; cell = q.Value; tx = x; ty = y; } }
        if (cell == null) return false;
        wide = 1; if (Name(tx, ty, cell.Ban)) return true;   // learned a moment ago
        if (Trace != null) {   // how close is the best known one? That tells why this has to be learned
            double z = 0; int w = -1, xx = (int)Math.Round(gx + tx * tile - camX), yy = (int)Math.Round(gy + ty * tile - camY); foreach (var t in known) for (int j = 0; j < t.NH; j++) for (int i = 0; i < t.NW; i++) for (int o = 0; o < 25; o++) { double v = t.Like(now, xx - (int)Math.Round(i * tile) + o % 5 - 2, yy - (int)Math.Round(j * tile) + o / 5 - 2); if (v > z) { z = v; w = known.IndexOf(t); } }
            Note("learn " + tx + "," + ty + " tile " + tile.ToString("0.00") + " nearest T" + w + " " + z.ToString("0.00") + " look " + look + " raw " + raw);
        }
        learning = true; bool ok = false; string why = "no corners";
        try {
            Empty(); cell.Next = g.Now + 20000; ox = gx - camX; oy = gy - camY; int px = (int)(ox + (tx + 0.5) * tile), py = (int)(oy + (ty + 0.5) * tile), q0 = (int)(tile / 2);
            var near0 = now.Near(px, py, q0); var still0 = g.Grab(near0.X, near0.Y, near0.W, near0.H); if (Changed(near0, still0, 40) > near0.P.Length * 0.2) { Note("moves"); return true; }   // ore on a belt
            pic = now; var b = Measure(px, py); if (b == null) { if (++dull > 6 && all.Count == 0) { grid = false; dull = 0; } return true; }
            dull = 0; Snap(b); var n = new Template { W = b.W, H = b.H, NW = Math.Max(1, (int)Math.Round(b.W / tile)), NH = Math.Max(1, (int)Math.Round(b.H / tile)), Tile = tile, P = Cut(pic, b) }; n.Ready(); Learned++; Measured++;
            int x = (int)Math.Round(b.Cx), y = (int)Math.Round(b.Cy), rx = (int)(b.W * 1.1), ry = (int)(b.H * 1.1), ex = (int)Math.Round((b.X - ox) / tile), ey = (int)Math.Round((b.Y - oy) / tile);
            g.Move(x, y); var h = g.Grab(x - rx, y - ry, 2 * rx, 2 * ry); unsure = true; g.Key(); Pause(look); var c = g.Grab(h.X, h.Y, h.W, h.H);
            // With the item in the hand, the game draws the building over the ghost. Only the key may have made the difference.
            var start = Part(pic, c); int inside = 0, outside = 0, ni = 0, no = 0; double red = 0, green = 0, blue = 0;
            for (int i = 0; i < c.P.Length; i++) {
                double u = Math.Abs(c.X + i % c.W - b.Cx) / b.W, v = Math.Abs(c.Y + i / c.W - b.Cy) / b.H; bool ch = Diff(h.P[i], c.P[i]) > 30;
                if (u < 0.5 && v < 0.5) { if (u > 0.25 && v > 0.25) continue; ni++; if (ch) { inside++; red += c.P[i] >> 16 & 255; green += c.P[i] >> 8 & 255; blue += c.P[i] & 255; } } else if (u > 0.65 || v > 0.65) { if (Ghost(start.P[i])) continue; no++; if (ch) outside++; }
            }
            Note("box " + b.W + "x" + b.H + " inside " + inside + "/" + ni + " outside " + outside + "/" + no + " colour " + (int)(red / Math.Max(1, inside)) + "," + (int)(green / Math.Max(1, inside)) + "," + (int)(blue / Math.Max(1, inside)));
            full = inside >= 0.15 * ni; unsure = false;
            n.K = new Kind(); Entry e = null;
            if (!full) { why = "no item"; n.K.Until = g.Now + 120000; Missing++; known.Add(n); }   // not carried
            else if (outside > 0.45 * no) why = "too big";   // something bigger than the ghost is in the hand, such as a drill picked from ore
            else if (red > green * 1.35 && red > blue * 1.35) why = "red";   // the game says it can't be built here: this is no ghost
            else {
                ok = true; why = "learned T" + known.Count; var k = n.K; k.Hover = Cut(h, b); k.Hand = Cut(c, b); k.Look = new Template { W = b.W, H = b.H, NW = n.NW, NH = n.NH, Tile = tile, P = k.Hand }; k.Look.Ready();
                var shown = new Pic { W = b.W, H = b.H, P = k.Hand };
                foreach (var o in known.Where(t => t.K != null && t.K.Hand != null && t.W == n.W && t.H == n.H).Select(t => t.K).Distinct()) { long diff = 0; for (int i = 0; i < k.Hand.Length; i++) diff += Diff(k.Hand[i], o.Hand[i]); if (o.Look.Like(shown, 0, 0) > 0.97 && diff < 18L * k.Hand.Length) { n.K = o; break; } }
                known.Add(n); hand = n.K;
                // the item is in the hand already, so build it: that is also the proof that this works
                e = new Entry { X = ex, Y = ey, T = n, Sure = true }; all.Add(e);
                for (int v = 0; v < n.NH; v++) for (int u = 0; u < n.NW; u++) { Cell q; if (!cells.TryGetValue(Key(ex + u, ey + v), out q)) cells[Key(ex + u, ey + v)] = q = new Cell(); q.E = e; q.Unknown = false; }
                if (Ready(e)) { g.Move(x, y); Hit(e); }
            }
            if (!ok) for (int v = 0; v < n.NH; v++) for (int u = 0; u < n.NW; u++) bad.Add(Key(ex + u, ey + v));
            Keep(h, "hover"); Keep(c, why);
            foreach (var q in cells.Values) if (q.Unknown && q.Next < g.Now + 15000) q.Next = 0;   // perhaps they are this kind
            return true;
        } finally { learning = false; if (!ok) { if (why != "no item") bad.Add(Key(tx, ty)); Note(why); } else Note(why + " K" + known.FindIndex(t => t.K == hand) + (Peek == null ? "" : Peek())); }
    }

    // --- remembering ---
    public static void Save(string file, List<Template> l) {
        using (var w = new BinaryWriter(File.Create(file))) {
            var ok = l.Where(t => t.K != null && t.K.Hand != null && t.K.Good).ToList(); var kinds = ok.Select(t => t.K).Distinct().ToList(); w.Write(1); w.Write(kinds.Count);
            foreach (var k in kinds) { w.Write(k.Look.W); w.Write(k.Look.H); w.Write(k.Look.NW); w.Write(k.Look.NH); w.Write(k.Look.Tile); w.Write(k.Flips); w.Write(k.Checked); foreach (int p in k.Hover) w.Write(p); foreach (int p in k.Hand) w.Write(p); }
            w.Write(ok.Count); foreach (var t in ok) { w.Write(t.W); w.Write(t.H); w.Write(t.NW); w.Write(t.NH); w.Write(t.Tile); w.Write(kinds.IndexOf(t.K)); foreach (int p in t.P) w.Write(p); }
        }
    }
    public static List<Template> Load(string file) {
        var l = new List<Template>();
        using (var r = new BinaryReader(File.OpenRead(file))) {
            if (r.ReadInt32() != 1) return l; var kinds = new List<Kind>(); int n = r.ReadInt32();
            Func<int, int[]> px = c => { var a = new int[c]; for (int i = 0; i < c; i++) a[i] = r.ReadInt32(); return a; };
            for (int i = 0; i < n; i++) { var t = new Template { W = r.ReadInt32(), H = r.ReadInt32(), NW = r.ReadInt32(), NH = r.ReadInt32(), Tile = r.ReadDouble() }; var k = new Kind { Flips = r.ReadBoolean(), Checked = r.ReadBoolean(), Good = true, Look = t }; k.Hover = px(t.W * t.H); k.Hand = t.P = px(t.W * t.H); t.Ready(); kinds.Add(k); }
            n = r.ReadInt32(); for (int i = 0; i < n; i++) { var t = new Template { W = r.ReadInt32(), H = r.ReadInt32(), NW = r.ReadInt32(), NH = r.ReadInt32(), Tile = r.ReadDouble() }; t.K = kinds[r.ReadInt32()]; t.P = px(t.W * t.H); t.Ready(); l.Add(t); }
        }
        return l;
    }
}
