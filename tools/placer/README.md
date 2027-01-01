# Blueprint placer for Windows

Clicks a blueprint's ghosts into place with the mouse. It is not a mod, so achievements stay on. Instructions are in its window.

- `Core.cs`: reads the blueprint and plans the clicks. `App.cs`: window, hotkeys, mouse and keyboard.
- Build: `mcs -target:winexe -out:BlueprintPlacer.exe Core.cs App.cs -r:System.Web.Extensions,System.Windows.Forms,System.Drawing`
- Test: `mcs -out:Test.exe Core.cs Test.cs -r:System.Web.Extensions && mono Test.exe ../../blueprints/*.txt`
