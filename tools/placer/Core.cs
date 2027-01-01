// Reads a blueprint and works out where to click. No Windows calls here, so it can be tested anywhere.
using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Text;
using System.Web.Script.Serialization;

public class Ent {
    public string Name, Quality = "normal", Kind = "";
    public double X, Y; public int Dir; public bool Mirror; public double W = 1, H = 1;
    public bool Under { get { return Name.EndsWith("underground-belt") || Name == "pipe-to-ground"; } }
}

public class Blueprint {
    public string Label = "Blueprint"; public List<Ent> Ents = new List<Ent>(); public int Skipped;

    const string SIZES = "wooden-chest:1:1 iron-chest:1:1 steel-chest:1:1 bottomless-chest:1:1 stone-furnace:2:2 electric-furnace:3:3 steel-furnace:2:2 recycler:2:4 boiler:3:2 heat-exchanger:3:2 small-electric-pole:1:1 big-electric-pole:2:2 medium-electric-pole:1:1 substation:2:2 steam-engine:3:5 steam-turbine:3:5 offshore-pump:1:1 inserter:1:1 fast-inserter:1:1 long-handed-inserter:1:1 burner-inserter:1:1 bulk-inserter:1:1 stack-inserter:1:1 pipe:1:1 radar:3:3 small-lamp:1:1 pipe-to-ground:1:1 assembling-machine-1:3:3 assembling-machine-2:3:3 assembling-machine-3:3:3 oil-refinery:5:5 chemical-plant:3:3 centrifuge:3:3 biochamber:3:3 crusher:2:3 foundry:5:5 electromagnetic-plant:4:4 cryogenic-plant:5:5 stone-wall:1:1 lab:3:3 biolab:5:5 car:2:2 tank:2:3 gate:1:1 solar-panel:3:3 accumulator:2:2 electric-energy-interface:2:2 land-mine:1:1 passive-provider-chest:1:1 active-provider-chest:1:1 storage-chest:1:1 buffer-chest:1:1 requester-chest:1:1 rocket-silo:9:9 cargo-landing-pad:8:8 roboport:4:4 storage-tank:3:3 pump:1:2 one-way-valve:1:1 overflow-valve:1:1 top-up-valve:1:1 beacon:3:3 nuclear-reactor:5:5 heating-tower:3:3 heat-pipe:1:1 simple-entity-with-force:1:1 simple-entity-with-owner:1:1 spidertron:2:2 infinity-chest:1:1 infinity-pipe:1:1 burner-generator:3:5 heat-interface:1:1 linked-chest:1:1 proxy-container:1:1 transport-belt:1:1 fast-transport-belt:1:1 express-transport-belt:1:1 turbo-transport-belt:1:1 underground-belt:1:1 fast-underground-belt:1:1 express-underground-belt:1:1 turbo-underground-belt:1:1 splitter:2:1 fast-splitter:2:1 express-splitter:2:1 turbo-splitter:2:1 loader:1:2 fast-loader:1:2 express-loader:1:2 turbo-loader:1:2 linked-belt:1:1 lane-splitter:1:1 electric-mining-drill:3:3 burner-mining-drill:2:2 pumpjack:3:3 big-mining-drill:5:5 gun-turret:2:2 railgun-turret:3:5 rocket-turret:3:3 laser-turret:2:2 tesla-turret:4:4 artillery-turret:3:3 legacy-straight-rail:2:2 legacy-curved-rail:4:4 straight-rail:2:2 half-diagonal-rail:2:2 curved-rail-a:2:6 curved-rail-b:2:5 rail-ramp:4:16 elevated-straight-rail:2:2 elevated-half-diagonal-rail:2:2 elevated-curved-rail-a:2:6 elevated-curved-rail-b:2:5 rail-support:3:3 locomotive:2:6 cargo-wagon:2:5 fluid-wagon:2:5 artillery-wagon:2:5 train-stop:2:2 rail-signal:1:1 rail-chain-signal:1:1 infinity-cargo-wagon:2:5 flamethrower-turret:2:3 arithmetic-combinator:1:2 decider-combinator:1:2 constant-combinator:1:1 programmable-speaker:1:1 power-switch:2:2 display-panel:1:1 selector-combinator:1:2 cargo-bay:4:4 landing-pad-unloading-bay:4:4 asteroid-collector:3:3 thruster:4:5 agricultural-tower:3:3 lightning-rod:1:1 lightning-collector:2:2 fusion-generator:3:5 fusion-reactor:6:6 tree-plant:2:2 yumako-tree:2:2 jellystem:2:2";
    static readonly Dictionary<string, double[]> Size = SIZES.Trim().Split(' ').Select(s => s.Split(':'))
        .Where(p => p.Length == 3).GroupBy(p => p[0]).ToDictionary(g => g.Key, g => new[] { double.Parse(g.First()[1]), double.Parse(g.First()[2]) });

    static bool Unsupported(string n) {   // the rail planner and vehicles do not build with one click on a ghost
        return (n.Contains("rail") && !n.Contains("signal") && n != "railgun-turret") || n.EndsWith("wagon") || n == "locomotive" || n == "car" || n == "tank" || n == "spidertron";
    }

    public static List<Blueprint> Parse(string text) {
        text = new string((text ?? "").Where(c => !char.IsWhiteSpace(c)).ToArray());
        if (text.Length < 10 || text[0] != '0') throw new Exception("This is not a blueprint string.");
        string json;
        try {
            byte[] raw = Convert.FromBase64String(text.Substring(1));
            using (var z = new DeflateStream(new MemoryStream(raw, 2, raw.Length - 2), CompressionMode.Decompress))
            using (var r = new StreamReader(z, Encoding.UTF8)) json = r.ReadToEnd();
        } catch (Exception) { throw new Exception("The blueprint string is damaged or incomplete."); }
        var js = new JavaScriptSerializer { MaxJsonLength = int.MaxValue, RecursionLimit = 200 };
        var all = new List<Blueprint>();
        Walk((Dictionary<string, object>)js.DeserializeObject(json), "", all);
        if (all.Count == 0) throw new Exception("There is no building in this blueprint.");
        return all;
    }

    static double Num(object o) { return Convert.ToDouble(o, System.Globalization.CultureInfo.InvariantCulture); }

    static void Walk(Dictionary<string, object> d, string prefix, List<Blueprint> all) {
        object o;
        if (d.TryGetValue("blueprint_book", out o)) {
            var book = (Dictionary<string, object>)o; object list;
            string name = prefix + (book.ContainsKey("label") ? book["label"] + " / " : "");
            if (book.TryGetValue("blueprints", out list)) foreach (Dictionary<string, object> b in (IEnumerable)list) Walk(b, name, all);
        }
        if (!d.TryGetValue("blueprint", out o)) return;
        var bp = (Dictionary<string, object>)o; object es;
        if (!bp.TryGetValue("entities", out es)) return;
        long v = bp.ContainsKey("version") ? Convert.ToInt64(bp["version"]) : 0;
        int quarter = (v >> 48) >= 2 ? 4 : 2;   // 16 directions since 2.0, 8 before
        var res = new Blueprint { Label = prefix + (bp.ContainsKey("label") ? bp["label"] : "Blueprint") };
        foreach (Dictionary<string, object> e in (IEnumerable)es) {
            var p = (Dictionary<string, object>)e["position"];
            var n = new Ent { Name = (string)e["name"], X = Num(p["x"]), Y = Num(p["y"]) };
            if (Unsupported(n.Name)) { res.Skipped++; continue; }
            if (e.ContainsKey("direction")) n.Dir = Convert.ToInt32(e["direction"]);
            if (e.ContainsKey("quality")) n.Quality = (string)e["quality"];
            if (e.ContainsKey("mirror")) n.Mirror = Convert.ToBoolean(e["mirror"]);
            if (e.ContainsKey("type")) n.Kind = (string)e["type"];
            double[] s;
            if (Size.TryGetValue(n.Name, out s)) { bool side = (n.Dir / quarter) % 2 == 1; n.W = side ? s[1] : s[0]; n.H = side ? s[0] : s[1]; }
            res.Ents.Add(n);
        }
        if (res.Ents.Count > 0) all.Add(res);
    }

    // Two small buildings, far apart but on the same screen, that the player can point at exactly.
    public void Points(out int a, out int b) {
        var small = Enumerable.Range(0, Ents.Count).Where(i => Ents[i].W == 1 && Ents[i].H == 1).ToList();
        if (small.Count < 2) small = Enumerable.Range(0, Ents.Count).ToList();
        int first = small.OrderBy(i => Ents[i].X + Ents[i].Y).First();
        var near = small.Where(i => Math.Abs(Ents[i].X - Ents[first].X) <= 24 && Math.Abs(Ents[i].Y - Ents[first].Y) <= 13);
        a = first; b = near.OrderByDescending(i => Math.Pow(Ents[i].X - Ents[first].X, 2) + Math.Pow(Ents[i].Y - Ents[first].Y, 2)).First();
    }
}

// Blueprint tiles -> screen pixels: a zoom, a quarter turn and a shift.
public class View {
    public double Scale, OX, OY; public int Turn;
    static void Rot(int t, ref double x, ref double y) { for (; t > 0; t--) { double k = x; x = -y; y = k; } }
    public void Screen(double x, double y, out double sx, out double sy) { Rot(Turn, ref x, ref y); sx = OX + Scale * x; sy = OY + Scale * y; }
    public void Tile(double sx, double sy, out double x, out double y) { x = (sx - OX) / Scale; y = (sy - OY) / Scale; Rot((4 - Turn) % 4, ref x, ref y); }
    public void Pin(Ent e, double sx, double sy) { double x, y; Screen(e.X, e.Y, out x, out y); OX += sx - x; OY += sy - y; }

    public static View From(Ent a, double ax, double ay, Ent b, double bx, double by) {
        double dx = b.X - a.X, dy = b.Y - a.Y, px = bx - ax, py = by - ay;
        double tiles = Math.Sqrt(dx * dx + dy * dy), pix = Math.Sqrt(px * px + py * py);
        if (tiles < 2) throw new Exception("Points 1 and 2 are too close together. Pick two that are further apart.");
        double turn = (Math.Atan2(py, px) - Math.Atan2(dy, dx)) / (Math.PI / 2); int q = (int)Math.Round(turn);
        // both points may be up to about a third of a tile off
        if (pix / tiles < 6 || pix / tiles > 200 || Math.Abs(turn - q) * Math.PI / 2 > Math.Min(0.25, 0.7 / tiles + 0.01))
            throw new Exception("The two points do not match the blueprint. Point at the centre of 1, then of 2, and try again.");
        var v = new View { Scale = pix / tiles, Turn = ((q % 4) + 4) % 4 };
        double x, y; v.Screen((a.X + b.X) / 2, (a.Y + b.Y) / 2, out x, out y);
        v.OX = (ax + bx) / 2 - x; v.OY = (ay + by) / 2 - y;
        return v;
    }
}

public enum Do { Clear, Pick, Place }
public class Step { public Do What; public double X, Y; public int Ent = -1; public bool First; }

public static class Planner {
    public const double Reach = 9.5;   // the game allows 10 tiles

    // left, top, width, height: the game's picture on the screen. The character stands in its middle.
    public static List<Step> Plan(Blueprint bp, View v, double left, double top, double width, double height, HashSet<int> done, HashSet<string> skip, out int hidden, out int under) {
        double cx = left + width / 2, cy = top + height / 2, tx, ty; v.Tile(cx, cy, out tx, out ty);
        var steps = new List<Step>(); hidden = under = 0;
        var todo = new List<int>();
        for (int i = 0; i < bp.Ents.Count; i++) {
            var e = bp.Ents[i]; double d = Math.Sqrt((e.X - tx) * (e.X - tx) + (e.Y - ty) * (e.Y - ty)), sx, sy;
            if (done.Contains(i) || skip.Contains(e.Name) || d > Reach) continue;
            if (Math.Abs(e.X - tx) < e.W / 2 + 0.5 && Math.Abs(e.Y - ty) < e.H / 2 + 0.5) { under++; continue; }   // where the player stands
            v.Screen(e.X, e.Y, out sx, out sy);
            if (Covered(sx - left, sy - top, width, height)) { hidden++; continue; }
            todo.Add(i);
        }
        if (todo.Count == 0) return steps;
        double fx, fy; Free(bp, v, tx, ty, left, top, width, height, out fx, out fy);
        // Undergrounds: entrances before exits, so that each exit finds its entrance.
        foreach (var g in todo.GroupBy(i => { var e = bp.Ents[i]; return e.Name + "|" + e.Quality + "|" + e.Dir + "|" + e.Mirror + "|" + e.Kind; })
                              .OrderBy(g => bp.Ents[g.First()].Under ? (bp.Ents[g.First()].Kind == "output" ? 2 : 1) : 0).ThenBy(g => g.Key)) {
            bool first = true;
            foreach (int i in g.OrderBy(i => bp.Ents[i].Y).ThenBy(i => bp.Ents[i].X)) {
                var e = bp.Ents[i]; double sx, sy; v.Screen(e.X, e.Y, out sx, out sy);
                if (first || e.Under) {   // the game turns an underground in the hand after each one
                    steps.Add(new Step { What = Do.Clear, X = fx, Y = fy });
                    steps.Add(new Step { What = Do.Pick, X = sx, Y = sy });
                }
                steps.Add(new Step { What = Do.Place, X = sx, Y = sy, Ent = i, First = first }); first = false;
            }
        }
        steps.Add(new Step { What = Do.Clear, X = fx, Y = fy });
        return steps;
    }

    // Places where the game's own panels are.
    static bool Covered(double x, double y, double w, double h) {
        return x < 4 || y < 4 || x > w - 4 || y > h - 4 || (y > h * 0.88 && Math.Abs(x - w / 2) < w * 0.33) || (x > w * 0.85 && y < h * 0.33);
    }

    // The spot nearest to the character with no building of the blueprint under it: the key only empties the hand there.
    static void Free(Blueprint bp, View v, double tx, double ty, double left, double top, double w, double h, out double fx, out double fy) {
        var near = bp.Ents.Where(e => Math.Abs(e.X - tx) < 25 && Math.Abs(e.Y - ty) < 25).ToList();
        for (double r = 0; r < 18; r += 0.5)
            for (int k = 0; k < (r == 0 ? 1 : 24); k++) {
                double x = tx + r * Math.Cos(k * Math.PI / 12), y = ty + r * Math.Sin(k * Math.PI / 12);
                if (near.Any(e => Math.Abs(e.X - x) < e.W / 2 + 0.3 && Math.Abs(e.Y - y) < e.H / 2 + 0.3)) continue;
                v.Screen(x, y, out fx, out fy);
                if (!Covered(fx - left, fy - top, w, h)) return;
            }
        throw new Exception("There is no free ground near you to empty the hand on. Stand nearer to the edge of the blueprint.");
    }
}
