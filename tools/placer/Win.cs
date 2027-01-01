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
        found = h; return Area(h, out r);
    }
    static IntPtr found;
    // Quick check while working: is the window that Game() found still in front?
    public static bool Still(out Rectangle r) { r = Rectangle.Empty; return GetForegroundWindow() == found && Area(found, out r); }
    static bool Area(IntPtr h, out Rectangle r) {
        r = Rectangle.Empty; R c; P p = new P(); if (!GetClientRect(h, out c) || !ClientToScreen(h, ref p)) return false;
        r = new Rectangle(p.X, p.Y, c.Ri - c.L, c.B - c.T); return r.Width > 200;
    }
    static void Send(params IN[] i) { if (SendInput((uint)i.Length, i, Marshal.SizeOf(typeof(IN))) == 0) throw new Exception("Windows refused the click. If Factorio runs as administrator, start this program as administrator too."); }
    [DllImport("user32.dll")] static extern short GetAsyncKeyState(int vk);
    [DllImport("user32.dll")] public static extern bool SetWindowDisplayAffinity(IntPtr h, uint a);
    public static bool Held(uint scan) { return (GetAsyncKeyState((int)MapVirtualKey(scan, 1)) & 0x8000) != 0; }
    static IN To(double x, double y) {
        int l = GetSystemMetrics(76), t = GetSystemMetrics(77), w = GetSystemMetrics(78), h = GetSystemMetrics(79);
        var i = new IN(); i.u.mi.dx = (int)Math.Ceiling((Math.Round(x) - l) * 65536.0 / w) ; i.u.mi.dy = (int)Math.Ceiling((Math.Round(y) - t) * 65536.0 / h);
        i.u.mi.flags = 0x0001 | 0x8000 | 0x4000; return i;
    }
    public static P Move(double x, double y) { Send(To(x, y)); return new P { X = (int)Math.Round(x), Y = (int)Math.Round(y) }; }
    // In one go: button up, mouse to here, button down.
    public static P Press(double x, double y, bool up) {
        var a = new IN(); a.u.mi.flags = 4; var b = new IN(); b.u.mi.flags = 2; Send(up ? new[] { a, To(x, y), b } : new[] { To(x, y), b });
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
    protected override void OnHandleCreated(EventArgs e) { base.OnHandleCreated(e); Opacity = 0.9; try { Win.SetWindowDisplayAffinity(Handle, 0x11); } catch (Exception) { } }   // not in the picture that the program looks at
    public void Away() { if (Visible) Hide(); }
    public void Say(string s, Rectangle game) { l.Text = s; Location = new Point(game.Left + 12, game.Top + 12); if (!Visible) Show(); }
}
