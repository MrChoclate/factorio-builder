// GhostPlacer: press F7 in the game and it finds and builds the ghosts around the character.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

class Screen1 : IGame {
    readonly Rectangle r; readonly ushort scan; readonly int ms; readonly Func<bool> stop; Win.P want; bool moved;
    public Screen1(Rectangle game, ushort key, int delay, Func<bool> stopped) { r = game; scan = key; ms = delay; stop = stopped; }
    public int W { get { return r.Width; } } public int H { get { return r.Height; } }
    void Check() {
        Win.P now; Win.GetCursorPos(out now); Rectangle g;
        if (stop() || (moved && Math.Abs(now.X - want.X) + Math.Abs(now.Y - want.Y) > 6)) throw new StopException("Stopped.");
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
    public void Wait(int t) { Thread.Sleep(t); }
    public void Key() { Check(); Win.Key(scan, true); try { Thread.Sleep(ms); } finally { Win.Key(scan, false); } }
    public void Escape() { Check(); Win.Key(1, true); try { Thread.Sleep(ms); } finally { Win.Key(1, false); } }
    public void Click() { Check(); Win.Button(true); try { Thread.Sleep(ms); } finally { Win.Button(false); } }
    readonly System.Diagnostics.Stopwatch clock = System.Diagnostics.Stopwatch.StartNew(); public long Now { get { return clock.ElapsedMilliseconds; } }
    public void Say(string s) { }
}

class Auto : Form {
    readonly Label help = new Label { Dock = DockStyle.Fill, Padding = new Padding(14) }, status = new Label { Dock = DockStyle.Bottom, Height = 56, Padding = new Padding(10), BackColor = Color.FromArgb(150, 75, 0), ForeColor = Color.White, Text = "Ready. Go to the game and press F7." };
    readonly TextBox key = new TextBox { Width = 60, ReadOnly = true, TextAlign = HorizontalAlignment.Center };
    readonly NumericUpDown delay = new NumericUpDown { Width = 60, Minimum = 34, Maximum = 200, Value = 34 };
    readonly Overlay over = new Overlay(); List<Template> known = new List<Template>(); Size knownFor;
    ushort scan = 0x10; volatile bool stop, running;
    public Auto() {
        Text = "Ghost placer for Factorio"; Font = new Font("Segoe UI", 10); ClientSize = new Size(470, 420); FormBorderStyle = FormBorderStyle.FixedSingle; MaximizeBox = false; AutoScaleMode = AutoScaleMode.Dpi;
        help.Text = "1. Put your blueprint down as ghosts and carry the buildings.\n\n2. Stand still near them on free natural ground (not ore, water or concrete), with no game window open.\n\n" +
            "3. Press F7. It finds the blue ghosts within reach and builds them. Leave the mouse alone while it works.\n\n4. Walk on and press F7 again.\n\nF8, or moving the mouse, stops it.";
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
    protected override void WndProc(ref Message m) { if (m.Msg == 0x312) { if (m.WParam.ToInt32() == 8) stop = true; else if (!running) Go(); } base.WndProc(ref m); }
    void Say(string s) { status.Text = s; Rectangle g; if (Win.Game(out g)) over.Say(s, g); else over.Away(); }
    void Go() {
        Rectangle g; if (!Win.Game(out g)) { Say("Click on the Factorio window first, then press F7."); return; }
        if (knownFor != g.Size || known.Count > 150) { known = new List<Template>(); knownFor = g.Size; }
        int ms = (int)delay.Value; running = true; stop = false; over.Away(); status.Text = "Working...";
        new Thread(() => {
            string end; Finder f = null;
            try { Win.timeBeginPeriod(1); Thread.Sleep(200); f = new Finder(new Screen1(g, scan, ms, () => stop), ms, known); end = f.Run(); }
            catch (StopException e) { end = e.Message + (f == null ? "" : " " + f.Built + " built."); }
            catch (Exception e) { end = e.Message; }
            running = false; BeginInvoke((Action)(() => Say(end)));
        }) { IsBackground = true }.Start();
    }
    [STAThread] static void Main() { Win.DpiAware(); Application.EnableVisualStyles(); Application.Run(new Auto()); }
}
