using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

static class Win {
    [StructLayout(LayoutKind.Sequential)] public struct P { public int X, Y; }
    [StructLayout(LayoutKind.Sequential)] public struct R { public int L, T, Ri, B; }
    [StructLayout(LayoutKind.Sequential)] public struct MI { public int dx, dy; public uint data, flags, time; public IntPtr extra; }
    [StructLayout(LayoutKind.Sequential)] public struct KI { public ushort vk, scan; public uint flags, time; public IntPtr extra; }
    [StructLayout(LayoutKind.Explicit)] public struct U { [FieldOffset(0)] public MI mi; [FieldOffset(0)] public KI ki; }
    [StructLayout(LayoutKind.Sequential)] public struct IN { public uint type; public U u; }
    [DllImport("user32.dll")] static extern uint SendInput(uint n, IN[] i, int size);
    [DllImport("user32.dll")] public static extern bool GetCursorPos(out P p);
    [DllImport("user32.dll")] static extern int GetSystemMetrics(int i);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
    [DllImport("user32.dll")] static extern bool GetClientRect(IntPtr h, out R r);
    [DllImport("user32.dll")] static extern bool ClientToScreen(IntPtr h, ref P p);
    [DllImport("user32.dll")] public static extern bool RegisterHotKey(IntPtr h, int id, uint mod, uint vk);
    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr v);
    [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] public static extern uint MapVirtualKey(uint code, uint type);
    [DllImport("winmm.dll")] public static extern uint timeBeginPeriod(uint ms);

    public static void DpiAware() {
        try { if (SetProcessDpiAwarenessContext(new IntPtr(-4))) return; } catch (Exception) { }
        try { SetProcessDPIAware(); } catch (Exception) { }
    }
    // The game's picture on the screen, when the game is the window in front.
    public static bool Game(out Rectangle r) {
        r = Rectangle.Empty; IntPtr h = GetForegroundWindow(); uint pid; GetWindowThreadProcessId(h, out pid);
        try { if (!Process.GetProcessById((int)pid).ProcessName.ToLowerInvariant().Contains("factorio")) return false; } catch (Exception) { return false; }
        R c; P p = new P(); if (!GetClientRect(h, out c) || !ClientToScreen(h, ref p)) return false;
        r = new Rectangle(p.X, p.Y, c.Ri - c.L, c.B - c.T); return r.Width > 200;
    }
    static void Send(IN i) { if (SendInput(1, new[] { i }, Marshal.SizeOf(typeof(IN))) == 0) throw new Exception("Windows refused the click. If Factorio runs as administrator, start this program as administrator too."); }
    public static P Move(double x, double y) {
        int l = GetSystemMetrics(76), t = GetSystemMetrics(77), w = GetSystemMetrics(78), h = GetSystemMetrics(79);
        var i = new IN(); i.u.mi.dx = (int)Math.Ceiling((Math.Round(x) - l) * 65536.0 / w) ; i.u.mi.dy = (int)Math.Ceiling((Math.Round(y) - t) * 65536.0 / h);
        i.u.mi.flags = 0x0001 | 0x8000 | 0x4000; Send(i);
        return new P { X = (int)Math.Round(x), Y = (int)Math.Round(y) };
    }
    public static void Button(bool down) { var i = new IN(); i.u.mi.flags = down ? 2u : 4u; Send(i); }
    public static void Key(ushort scan, bool down) { var i = new IN { type = 1 }; i.u.ki.scan = scan; i.u.ki.flags = 8u | (down ? 0u : 2u); Send(i); }
}

// The status line over the game. It never takes the focus or a click.
class Overlay : Form {
    readonly Label l = new Label { AutoSize = true, ForeColor = Color.White, Font = new Font("Segoe UI", 12, FontStyle.Bold), Padding = new Padding(8) };
    public Overlay() {
        FormBorderStyle = FormBorderStyle.None; ShowInTaskbar = false; StartPosition = FormStartPosition.Manual; BackColor = Color.FromArgb(150, 75, 0);
        AutoSize = true; AutoSizeMode = AutoSizeMode.GrowAndShrink; Controls.Add(l);
    }
    protected override bool ShowWithoutActivation { get { return true; } }
    protected override CreateParams CreateParams { get { var c = base.CreateParams; c.ExStyle |= 0x08000000 | 0x20 | 0x8 | 0x80 | 0x80000; return c; } }
    protected override void OnHandleCreated(EventArgs e) { base.OnHandleCreated(e); Opacity = 0.9; }
    public void Say(string s, Rectangle game) { l.Text = s; Location = new Point(game.Left + 12, game.Top + 12); if (!Visible) Show(); }
}

class Map : Panel {
    public Blueprint Bp; public int A = -1, B = -1; public HashSet<int> Done; public Action Changed = delegate { };
    double zoom = 16, cx, cy; Point drag; bool moved; readonly ToolTip tip = new ToolTip(); int tipAt = -1;
    public Map() { DoubleBuffered = true; BackColor = Color.FromArgb(40, 44, 40); BorderStyle = BorderStyle.FixedSingle; }
    public void Centre() {
        if (Bp == null) return; var a = Bp.Ents[A]; var b = Bp.Ents[B]; cx = (a.X + b.X) / 2; cy = (a.Y + b.Y) / 2;
        zoom = Math.Max(5, Math.Min(28, Math.Min(Width / (Math.Abs(a.X - b.X) + 6), Height / (Math.Abs(a.Y - b.Y) + 6)))); Invalidate();
    }
    RectangleF Box(Ent e) { return new RectangleF((float)(Width / 2 + (e.X - e.W / 2 - cx) * zoom), (float)(Height / 2 + (e.Y - e.H / 2 - cy) * zoom), (float)(e.W * zoom - 1), (float)(e.H * zoom - 1)); }
    int At(Point p) { if (Bp != null) for (int i = 0; i < Bp.Ents.Count; i++) if (Box(Bp.Ents[i]).Contains(p)) return i; return -1; }
    static Color Of(string n) {
        if (n.Contains("belt") || n.Contains("splitter")) return Color.FromArgb(200, 165, 60); if (n.Contains("inserter")) return Color.FromArgb(90, 150, 210);
        if (n.Contains("pole") || n == "substation") return Color.FromArgb(190, 110, 60); if (n.Contains("pipe") || n.Contains("pump") || n.Contains("tank")) return Color.FromArgb(130, 130, 150);
        if (n.Contains("furnace")) return Color.FromArgb(170, 90, 80); if (n.Contains("chest")) return Color.FromArgb(150, 120, 90); return Color.FromArgb(95, 140, 100);
    }
    protected override void OnPaint(PaintEventArgs pe) {
        base.OnPaint(pe); if (Bp == null) return; var g = pe.Graphics;
        for (int i = 0; i < Bp.Ents.Count; i++) { var r = Box(Bp.Ents[i]); if (!r.IntersectsWith(ClientRectangle)) continue; using (var b = new SolidBrush(Done != null && Done.Contains(i) ? Color.FromArgb(70, 75, 70) : Of(Bp.Ents[i].Name))) g.FillRectangle(b, r); }
        foreach (int i in new[] { A, B }) {
            if (i < 0) continue; var r = Box(Bp.Ents[i]); float m = r.X + r.Width / 2, n = r.Y + r.Height / 2;
            using (var p = new Pen(Color.Red, 3)) g.DrawEllipse(p, m - 14, n - 14, 28, 28);
            using (var f = new Font("Segoe UI", 15, FontStyle.Bold)) { string s = i == A ? "1" : "2"; g.DrawString(s, f, Brushes.Black, m + 13, n - 27); g.DrawString(s, f, Brushes.White, m + 12, n - 28); }
        }
    }
    protected override void OnMouseDown(MouseEventArgs e) { Focus(); drag = e.Location; moved = false; }
    protected override void OnMouseMove(MouseEventArgs e) {
        if (e.Button != MouseButtons.None && (moved || Math.Abs(e.X - drag.X) + Math.Abs(e.Y - drag.Y) > 5)) { moved = true; cx -= (e.X - drag.X) / zoom; cy -= (e.Y - drag.Y) / zoom; drag = e.Location; Invalidate(); return; }
        int at = At(e.Location); if (at != tipAt) { tipAt = at; tip.SetToolTip(this, at < 0 ? "" : Bp.Ents[at].Name); }
    }
    protected override void OnMouseUp(MouseEventArgs e) {
        int i = At(e.Location); if (moved || i < 0) return;
        if (e.Button == MouseButtons.Left && i != B) A = i; else if (e.Button == MouseButtons.Right && i != A) B = i; else return;
        Changed(); Invalidate();
    }
    protected override void OnMouseWheel(MouseEventArgs e) { zoom = Math.Max(2, Math.Min(50, zoom * (e.Delta > 0 ? 1.25 : 0.8))); Invalidate(); }
}

class App : Form {
    readonly Button paste = new Button { Text = "1. Paste the blueprint string", Width = 330, Height = 34 };
    readonly ComboBox list = new ComboBox { Width = 330, DropDownStyle = ComboBoxStyle.DropDownList };
    readonly Label help = new Label { Width = 330, Height = 262 }, status = new Label { Dock = DockStyle.Bottom, Height = 46, Padding = new Padding(8), BackColor = Color.FromArgb(150, 75, 0), ForeColor = Color.White };
    readonly CheckedListBox items = new CheckedListBox { Width = 330, Height = 190, CheckOnClick = true };
    readonly TextBox key = new TextBox { Width = 60, ReadOnly = true, TextAlign = HorizontalAlignment.Center };
    readonly NumericUpDown delay = new NumericUpDown { Width = 60, Minimum = 10, Maximum = 200, Value = 25 };
    readonly Map map = new Map { Dock = DockStyle.Fill }; readonly Overlay over = new Overlay();
    List<Blueprint> all = new List<Blueprint>(); Blueprint bp; View view; readonly HashSet<int> done = new HashSet<int>();
    Win.P first; bool haveFirst; int anchor = -1; ushort scan = 0x10; volatile bool stop, running; readonly List<string> names = new List<string>();

    public App() {
        Text = "Blueprint placer for Factorio"; ClientSize = new Size(1040, 760); MinimumSize = new Size(800, 790); Font = new Font("Segoe UI", 9.5f); AutoScaleMode = AutoScaleMode.Dpi;
        help.Text = "2. In the game, place the blueprint as ghosts and stand inside it, on plain ground (not on ore or concrete). Carry the buildings. Do not change the zoom after this.\n\n" +
            "3. Point the mouse at the CENTRE of ghost 1 (see the picture) and press F6. Then point at ghost 2 and press F6.\n\n" +
            "4. Press F7: everything within reach is built. F8, or moving the mouse, stops it.\n\n" +
            "5. To go on: point at the centre of any building or ghost, press F9, walk, point at the same one, press F9 again. Then F7.\n\n" +
            "F10 tries again what is within reach.";
        var left = new FlowLayoutPanel { Dock = DockStyle.Left, Width = 350, FlowDirection = FlowDirection.TopDown, WrapContents = false, Padding = new Padding(6), AutoScroll = true };
        var row = new FlowLayoutPanel { Width = 335, Height = 64 };
        row.Controls.AddRange(new Control[] { new Label { Text = "Pipette key (Q, or A on AZERTY):", Width = 235, Height = 24, TextAlign = ContentAlignment.MiddleLeft }, key, new Label { Text = "Delay in ms (more = slower, safer):", Width = 235, Height = 24, TextAlign = ContentAlignment.MiddleLeft }, delay });
        left.Controls.AddRange(new Control[] { paste, list, help, new Label { Text = "Untick what you do not carry:", Width = 330, Height = 20 }, items, row });
        Controls.Add(map); Controls.Add(left); Controls.Add(status);
        status.Text = "Copy a blueprint string, then press the button.";
        paste.Click += delegate { Try(() => Load(Clipboard.GetText())); };
        list.SelectedIndexChanged += delegate { Pick(all[list.SelectedIndex]); };
        map.Changed = delegate { haveFirst = false; Say("Points changed. Point at ghost 1 in the game and press F6."); };
        key.KeyDown += (s, e) => { uint c = Win.MapVirtualKey((uint)e.KeyValue, 0); if (c > 0) { scan = (ushort)c; KeyName(); } e.SuppressKeyPress = true; };
    }
    void KeyName() { uint vk = Win.MapVirtualKey(scan, 1); key.Text = ((Keys)vk).ToString(); }
    public void Load(string s) { all = Blueprint.Parse(s); list.Items.Clear(); foreach (var b in all) list.Items.Add(b.Label + " (" + b.Ents.Count + ")"); list.SelectedIndex = 0; }
    void Pick(Blueprint b) {
        if (running) { stop = true; return; }
        bp = b; view = null; haveFirst = false; anchor = -1; done.Clear(); map.Bp = b; map.Done = done; b.Points(out map.A, out map.B); map.Centre();
        items.Items.Clear(); names.Clear();
        foreach (var g in b.Ents.GroupBy(e => e.Name).OrderByDescending(g => g.Count())) { names.Add(g.Key); items.Items.Add(g.Count() + " x " + g.Key, true); }
        Say("Place the ghosts in the game, point at ghost 1 and press F6." + (b.Skipped > 0 ? " " + b.Skipped + " rails or vehicles are left out." : ""));
    }
    protected override void OnHandleCreated(EventArgs e) {
        base.OnHandleCreated(e); if (Program.Shot) return; KeyName(); string taken = "";
        foreach (int f in new[] { 6, 7, 8, 9, 10 }) if (!Win.RegisterHotKey(Handle, f, 0x4000, (uint)(0x6F + f))) taken += " F" + f;
        if (taken != "") status.Text = "Another program uses" + taken + ". Close it and start this again.";
    }
    protected override void WndProc(ref Message m) { if (m.Msg == 0x312) { int f = m.WParam.ToInt32(); Try(() => Hot(f)); } base.WndProc(ref m); }
    void Try(Action a) { try { a(); } catch (Exception e) { Say(e.Message); } }
    void Say(string s) { status.Text = s; Rectangle g; if (!Program.Shot && Win.Game(out g)) over.Say(s, g); else over.Hide(); }

    int Nearest(Win.P p) {
        double x, y; view.Tile(p.X, p.Y, out x, out y);
        int i = Enumerable.Range(0, bp.Ents.Count).OrderBy(k => Math.Max(Math.Abs(bp.Ents[k].X - x) - bp.Ents[k].W / 2, Math.Abs(bp.Ents[k].Y - y) - bp.Ents[k].H / 2)).First();
        return Math.Abs(bp.Ents[i].X - x) > bp.Ents[i].W / 2 + 0.5 || Math.Abs(bp.Ents[i].Y - y) > bp.Ents[i].H / 2 + 0.5 ? -1 : i;
    }
    void Hot(int f) {
        if (f == 8) { stop = true; return; }
        if (running) return;
        if (bp == null) { Say("Paste a blueprint string in the program first."); return; }
        Win.P p; Win.GetCursorPos(out p); Rectangle g;
        if (!Win.Game(out g)) { Say("Click on the Factorio window first."); return; }
        if (f == 6) {
            if (!haveFirst) { first = p; haveFirst = true; view = null; Say("Ghost 1 noted. Now point at the centre of ghost 2 (" + bp.Ents[map.B].Name + ") and press F6."); return; }
            haveFirst = false; anchor = -1; view = View.From(bp.Ents[map.A], first.X, first.Y, bp.Ents[map.B], p.X, p.Y); Say("Aim is set. Press F7 to build what is within reach."); return;
        }
        if (view == null) { Say("Point at ghosts 1 and 2 with F6 first."); return; }
        if (f == 9) {
            if (anchor < 0) {
                anchor = Nearest(p); if (anchor < 0) { Say("There is nothing of the blueprint under the mouse."); return; }
                Say("Walk now. Then point at the centre of this same " + bp.Ents[anchor].Name + " and press F9."); return;
            }
            view.Pin(bp.Ents[anchor], p.X, p.Y); anchor = -1; Say("Aim is set again. Press F7 to build."); return;
        }
        if (anchor >= 0) { Say("Point at the same " + bp.Ents[anchor].Name + " as before and press F9 first."); return; }
        if (f == 10) { double tx, ty; view.Tile(g.Left + g.Width / 2.0, g.Top + g.Height / 2.0, out tx, out ty); done.RemoveWhere(i => Math.Pow(bp.Ents[i].X - tx, 2) + Math.Pow(bp.Ents[i].Y - ty, 2) < 100); }
        int hidden; var skip = new HashSet<string>(names.Where((n, i) => !items.GetItemChecked(i)));
        var steps = Planner.Plan(bp, view, g.Left, g.Top, g.Width, g.Height, done, skip, out hidden);
        string note = hidden > 0 ? " " + hidden + " are behind the game's panels: walk a little or zoom out and do F6 again." : "";
        if (steps.Count == 0) { Say("Nothing left to build within reach." + note); return; }
        int ms = (int)delay.Value; running = true; stop = false; over.Hide();
        new Thread(() => {
            string end; try { end = Run(steps, g, ms); } catch (Exception e) { end = e.Message; }
            running = false; BeginInvoke((Action)(() => { map.Invalidate(); Say(end + " " + done.Count + " of " + bp.Ents.Count + " clicked." + note); }));
        }) { IsBackground = true }.Start();
    }

    string Run(List<Step> steps, Rectangle g, int ms) {
        Win.timeBeginPeriod(1); Thread.Sleep(150);   // let go of F7
        double grey = Panel(g); Win.P want = new Win.P(), now; bool moved = false; var recent = new List<int>(); int count = 0;
        foreach (var s in steps) {
            Win.GetCursorPos(out now); Rectangle r;
            if (stop || (moved && Math.Abs(now.X - want.X) + Math.Abs(now.Y - want.Y) > 6)) return "Stopped.";
            if (!Win.Game(out r) || r != g) return "Stopped: the game is no longer in front.";
            want = Win.Move(s.X, s.Y); moved = true; Thread.Sleep(ms);
            if (s.What == Do.Place) {
                Win.Button(true); try { Thread.Sleep(ms); } finally { Win.Button(false); }
                done.Add(s.Ent); recent.Add(s.Ent); if (recent.Count > 8) recent.RemoveAt(0);
                // With an empty hand a click opens the building's window instead. Look for that, and stop.
                if (s.First || ++count % 8 == 0) {
                    Thread.Sleep(40);
                    if (Panel(g) > grey + 0.25) { foreach (int i in recent) done.Remove(i); return "Stopped: a window opened, so you have probably run out of " + bp.Ents[s.Ent].Name + ". Close it with E, untick that item or get more, and press F7."; }
                }
            } else { Win.Key(scan, true); try { Thread.Sleep(ms); } finally { Win.Key(scan, false); } Thread.Sleep(ms); }
        }
        return "Done here.";
    }
    // How much of the middle of the picture has the grey of the game's windows.
    static double Panel(Rectangle g) {
        int w = Math.Min(400, g.Width / 2), h = Math.Min(300, g.Height / 2), n = 0;
        using (var b = new Bitmap(w, h, PixelFormat.Format32bppArgb)) {
            using (var c = Graphics.FromImage(b)) c.CopyFromScreen(g.Left + (g.Width - w) / 2, g.Top + (g.Height - h) / 2, 0, 0, b.Size);
            var d = b.LockBits(new Rectangle(0, 0, w, h), ImageLockMode.ReadOnly, b.PixelFormat); var px = new int[w * h]; Marshal.Copy(d.Scan0, px, 0, px.Length); b.UnlockBits(d);
            foreach (int p in px) { int r = p >> 16 & 255, q = p >> 8 & 255, l = p & 255; if (r > 28 && r < 72 && Math.Abs(r - q) < 4 && Math.Abs(r - l) < 4) n++; }
            return n / (double)px.Length;
        }
    }
}

static class Program {
    public static bool Shot;
    [STAThread] static void Main(string[] a) {
        Shot = a.Length == 2 && a[0] == "--preview"; if (!Shot) Win.DpiAware();
        Application.EnableVisualStyles(); var f = new App();
        if (a.Length > 0) f.Shown += delegate { f.Load(System.IO.File.ReadAllText(a[a.Length - 1])); };
        Application.Run(f);
    }
}
