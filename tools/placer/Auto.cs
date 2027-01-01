// GhostPlacer: press F7 in the game and it finds and builds the ghosts around the character.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

class Screen1 : IGame {
    readonly Rectangle r; readonly ushort scan; readonly int ms; readonly Func<bool> stop; Win.P want; bool moved;
    readonly Action<string> say; bool down; string said;
    public Screen1(Rectangle game, ushort key, int delay, Func<bool> stopped, Action<string> show) { r = game; scan = key; ms = delay; stop = stopped; say = show; }
    public int W { get { return r.Width; } } public int H { get { return r.Height; } }
    void Check() {
        Win.P now; Win.GetCursorPos(out now); Rectangle g;
        if (stop() || (moved && Math.Abs(now.X - want.X) + Math.Abs(now.Y - want.Y) > 80)) throw new StopException(stop() ? "Stopped." : "Stopped, because you moved the mouse. F7 goes on.");
        if (!Win.Still(out g)) throw new StopException("Stopped: the game is no longer in front.");
        if (g != r) throw new StopException("Stopped: the game window moved or changed size.");
    }
    public Pic Grab(int x, int y, int w, int h) {
        int x1 = Math.Min(W, x + w), y1 = Math.Min(H, y + h); x = Math.Max(0, x); y = Math.Max(0, y); w = Math.Max(1, x1 - x); h = Math.Max(1, y1 - y);
        var p = new Pic { X = x, Y = y, W = w, H = h, P = new int[w * h] };
        using (var b = new Bitmap(w, h, PixelFormat.Format32bppRgb)) {
            using (var c = Graphics.FromImage(b)) c.CopyFromScreen(r.Left + x, r.Top + y, 0, 0, b.Size);
            var d = b.LockBits(new Rectangle(0, 0, w, h), ImageLockMode.ReadOnly, b.PixelFormat); Marshal.Copy(d.Scan0, p.P, 0, p.P.Length); b.UnlockBits(d);
        }
        return p;
    }
    public void Move(int x, int y) { Check(); want = Win.Move(r.Left + x, r.Top + y); moved = true; }
    public void Press(int x, int y) { Check(); want = Win.Press(r.Left + x, r.Top + y, down); moved = down = true; }
    public void Release() { if (down) { down = false; Win.Button(false); } }
    // The player may use the mouse now. False until they have left it alone for a second.
    public bool Free() {
        Release(); Win.P a; Win.GetCursorPos(out a); if (moved) { last = want; moved = false; } if (!Near(a, last)) { last = a; used = Now; }
        return used < 0 || Now - used > 1000;
    }
    Win.P last; long used = -1; static bool Near(Win.P a, Win.P b) { return Math.Abs(a.X - b.X) + Math.Abs(a.Y - b.Y) < 4; }
    public int Walk() { int k = 0; for (int i = 0; i < 4; i++) if (Win.Held(new uint[] { 0x11, 0x1E, 0x1F, 0x20 }[i])) k |= 1 << i; return k; }   // where W, A, S and D are on a QWERTY keyboard
    public void Wait(int t) { if (t > 0) Thread.Sleep(t); Check(); }
    void Tap(ushort k) { Check(); Win.Key(k, true); try { Thread.Sleep(ms); } finally { Win.Key(k, false); } }
    public void Key() { Tap(scan); } public void Escape() { Tap(1); }
    public void Click() { Check(); Win.Button(true); try { Thread.Sleep(ms); } finally { Win.Button(false); } }
    readonly System.Diagnostics.Stopwatch clock = System.Diagnostics.Stopwatch.StartNew(); public long Now { get { return clock.ElapsedMilliseconds; } }
    public void Say(string s) { if (s != said) say(said = s); }
}

class Auto : Form {
    readonly Label help = new Label { Dock = DockStyle.Fill, Padding = new Padding(14) }, status = new Label { Dock = DockStyle.Bottom, Height = 56, Padding = new Padding(10), BackColor = Color.FromArgb(150, 75, 0), ForeColor = Color.White, Text = "Ready. Go to the game and press F7." };
    readonly TextBox key = new TextBox { Width = 60, ReadOnly = true, TextAlign = HorizontalAlignment.Center };
    readonly NumericUpDown delay = new NumericUpDown { Width = 60, Minimum = 34, Maximum = 200, Value = 34 };
    readonly Overlay over = new Overlay(); List<Template> known = new List<Template>(); Size knownFor;
    ushort scan = 0x10; volatile bool stop, running;
    public Auto() {
        Text = "Ghost placer 4 for Factorio"; Font = new Font("Segoe UI", 10); ClientSize = new Size(470, 420); FormBorderStyle = FormBorderStyle.FixedSingle; MaximizeBox = false; AutoScaleMode = AutoScaleMode.Dpi;
        help.Text = "1. Put your blueprint down as ghosts and carry the buildings.\n\n2. Press F7 in the game, with no game window open. It builds every ghost within reach, up to one per frame, and goes on while you walk.\n\n" +
            "3. The first time it sees a kind of building at this zoom, stand still on free natural ground (not ore, water or concrete) for about a second per kind. It remembers them, so keep the same zoom.\n\n4. Leave the mouse alone while it builds.\n\nF7 again, F8, or moving the mouse stops it.";
        var row = new FlowLayoutPanel { Dock = DockStyle.Bottom, Height = 72, Padding = new Padding(10, 0, 0, 0) };
        row.Controls.AddRange(new Control[] { new Label { Text = "Pipette key (Q, or A on AZERTY):", Width = 300, Height = 26 }, key, new Label { Text = "Delay in ms (more = slower, safer):", Width = 300, Height = 26 }, delay });
        Controls.Add(help); Controls.Add(row); Controls.Add(status);
        key.KeyDown += (s, e) => { uint c = Win.MapVirtualKey((uint)e.KeyValue, 0); if (c > 0) { scan = (ushort)c; KeyName(); } e.SuppressKeyPress = true; };
    }
    void KeyName() { key.Text = ((Keys)Win.MapVirtualKey(scan, 1)).ToString(); }
    protected override void OnHandleCreated(EventArgs e) {
        base.OnHandleCreated(e); KeyName();
        if (!Win.RegisterHotKey(Handle, 7, 0x4000, 0x76) | !Win.RegisterHotKey(Handle, 8, 0x4000, 0x77)) status.Text = "Another program uses F7 or F8 (perhaps the other placer). Close it and start this again.";
    }
    protected override void WndProc(ref Message m) { if (m.Msg == 0x312) { if (m.WParam.ToInt32() == 8 || running) stop = true; else Go(); } base.WndProc(ref m); }
    void Say(string s) { status.Text = s; Rectangle g; if (Win.Game(out g)) over.Say(s, g); else over.Away(); }
    void Go() {
        Rectangle g; if (!Win.Game(out g)) { Say("Click on the Factorio window first, then press F7."); return; }
        if (knownFor != g.Size) { known = new List<Template>(); knownFor = g.Size; try { if (File.Exists(Store)) known = Finder.Load(Store); } catch (Exception) { } }
        if (known.Count > 300) known.RemoveRange(0, known.Count - 300);
        int ms = (int)delay.Value; running = true; stop = false; over.Away(); status.Text = "Working...";
        work = new Thread(() => {
            string end; Finder f = null; Screen1 s = null; StreamWriter log = null; string dir = Path.GetDirectoryName(Store), pics = Path.Combine(dir, "pictures");
            try {   // stays on this computer: what was learned in the last run, and why
                Directory.CreateDirectory(pics); foreach (var old in Directory.GetFiles(pics, "*.png")) File.Delete(old);
                string l = Path.Combine(dir, "log.txt"); if (File.Exists(l)) File.Copy(l, Path.Combine(dir, "log-before.txt"), true); log = new StreamWriter(l) { AutoFlush = true }; log.WriteLine("version 4, " + DateTime.Now + ", " + g.Size + ", " + known.Count + " known");
                Finder.Trace = t => { if (!t.Contains(" hit ")) log.WriteLine(t); if (t.Contains(" learned ")) Finder.Save(Store, known); }; Finder.Shot = (p, n) => Png(p, Path.Combine(pics, n + ".png"));
            } catch (Exception) { Finder.Trace = null; Finder.Shot = null; }
            try { Win.timeBeginPeriod(1); Thread.Sleep(150); if (Finder.Shot != null) using (var b = new Bitmap(g.Width, g.Height)) { using (var c = Graphics.FromImage(b)) c.CopyFromScreen(g.Left, g.Top, 0, 0, b.Size); b.Save(Path.Combine(pics, "00 screen.png")); }
                s = new Screen1(g, scan, ms, () => stop, t => BeginInvoke((Action)(() => { if (running) Say(t); }))); f = new Finder(s, ms, known); f.Live(); end = ""; }
            catch (StopException e) { end = e.Message + (f == null ? "" : " " + f.Built + " built." + (f.Missing > 0 ? " Skipped what you do not carry." : "")); }
            catch (Exception e) { end = e.Message; }
            finally { if (s != null) s.Release(); }
            Finder.Trace = null; Finder.Shot = null; if (log != null) { log.WriteLine(end); log.Close(); }
            try { Directory.CreateDirectory(Path.GetDirectoryName(Store)); Finder.Save(Store, known); } catch (Exception) { }
            running = false; try { BeginInvoke((Action)(() => Say(end))); } catch (InvalidOperationException) { }
        }) { IsBackground = true }; work.Start();
    }
    static void Png(Pic p, string file) { using (var b = new Bitmap(p.W, p.H, PixelFormat.Format32bppRgb)) { var d = b.LockBits(new Rectangle(0, 0, p.W, p.H), ImageLockMode.WriteOnly, b.PixelFormat); Marshal.Copy(p.P, 0, d.Scan0, p.P.Length); b.UnlockBits(d); b.Save(file); } }
    Thread work; string Store { get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "GhostPlacer", knownFor.Width + "x" + knownFor.Height + ".bin"); } }
    protected override void OnFormClosing(FormClosingEventArgs e) { stop = true; if (work != null) work.Join(1500); base.OnFormClosing(e); }
    [STAThread] static void Main() { Win.DpiAware(); Application.EnableVisualStyles(); Application.Run(new Auto()); }
}
