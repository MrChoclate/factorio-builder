# Placers for Windows

Both build a blueprint's ghosts with the mouse. They are not mods, so achievements stay on. Instructions are in their windows.

- **GhostPlacer**: no setup. Press F7 and it finds the blue ghosts around the character on the screen. `Finder.cs` does the work, `Auto.cs` is the window.
- **BlueprintPlacer**: several times faster, but needs the blueprint string and two points to aim. `Core.cs` plans the clicks, `App.cs` is the window.

`Win.cs` holds the mouse, keyboard and window calls for both. Compile against the .NET Framework 4.7.2 reference assemblies (NuGet `Microsoft.NETFramework.ReferenceAssemblies.net472`), not Mono's own libraries:

    mcs -nostdlib -noconfig -target:winexe -out:GhostPlacer.exe Finder.cs Win.cs Auto.cs -r:REF/mscorlib.dll,REF/System.dll,REF/System.Core.dll,REF/System.Windows.Forms.dll,REF/System.Drawing.dll

Tests: `Test.cs` (with Core.cs) and `Test2.cs` (with Core.cs and Finder.cs) play them against a model of the game.
