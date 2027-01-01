# Placers for Windows

Both build a blueprint's ghosts with the mouse. They are not mods, so achievements stay on. Instructions are in their windows.

- **GhostPlacer**: no setup. Press F7 and it builds the blue ghosts around the character, up to one per frame, also while they walk, until F8. It learns each kind of building once (standing still, about a second each) and keeps that in `%LOCALAPPDATA%\GhostPlacer`, with a log and pictures of the last run. `Live.cs` follows the ground and builds, `Finder.cs` measures ghosts, `Auto.cs` is the window, `Test2.cs` plays it against a model of the game.
- **BlueprintPlacer**: several times faster, but needs the blueprint string and two points to aim. `Core.cs` plans the clicks, `App.cs` is the window.

`Win.cs` holds the mouse, keyboard and window calls for both. Compile against the .NET Framework 4.7.2 reference assemblies (NuGet `Microsoft.NETFramework.ReferenceAssemblies.net472`), not Mono's own libraries:

    mcs -nostdlib -noconfig -target:winexe -out:GhostPlacer.exe Finder.cs Live.cs Win.cs Auto.cs -r:REF/mscorlib.dll,REF/System.dll,REF/System.Core.dll,REF/System.Windows.Forms.dll,REF/System.Drawing.dll

Tests: `Test.cs` (with Core.cs) and `Test2.cs` (with Core.cs, Finder.cs and Live.cs) play them against a model of the game.
