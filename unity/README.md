# Unity VR viewer (Meta Quest + desktop)

`AssemblyViewerVR/` is a Unity 6 (6000.6.5f1, URP) project that shows any built project at a
workbench in VR: the model sits on a table, a panel shows the step text, and parts move in one
step at a time, highlighted orange. Underside steps show the model turned over, as you'd do on a
real bench. Without a headset it runs as a normal window with mouse and keyboard.

**Status (Windows, 13 Oct 2026):** the Windows build and its desktop mode are tested on the
OpenTorque gearbox (all 12 steps and the exploded view checked from screenshots). The Quest APK
builds (46 MB; manifest checked: VR launcher category, head tracking, OpenXR, arm64, API 32+) but
hasn't been run on a headset yet, so the headset controls are untested. The first Quest build takes
about 15 minutes (IL2CPP); later ones are faster.

To install on a Quest: enable developer mode (Meta Horizon phone app → Devices → Developer mode),
plug it in by USB-C, allow USB debugging in the headset, then
`<Unity>\Editor\Data\PlaybackEngines\AndroidPlayer\SDK\platform-tools\adb install -r Builds\Quest\AssemblyViewer.apk`.
It appears under Library → Unknown sources.

## Controls
| | Headset | Desktop |
|---|---|---|
| Next / previous step | A / B | → / ← |
| Exploded view | X | E |
| Play all steps | Y | Space |
| Turn / resize | right stick left-right / up-down | right-drag / scroll |
| Real size | click right stick | R |
| Move the model | hold grip (either hand) | |

## Show a project in it
```
asm build <name>      # if not built yet
asm unity <name>      # copies build/model.glb + steps_resolved.json into Assets/StreamingAssets/
```
Then press Play in Unity, or rebuild (below). The viewer builds everything at runtime from those
two files, so no scene editing is needed.

## Builds (Claude runs these in batch mode; the same items are in Unity's "Assembly Studio" menu)
- `AsmSetup.Configure`: player settings, OpenXR (Oculus Touch + Touch Plus profiles; Meta Quest
  feature on Android), the scene. Re-run after installing Android Build Support.
- `AsmSetup.BuildWindows` → `Builds/Windows/AssemblyViewer.exe`. Uses the headset through
  Quest Link if one is connected, otherwise desktop mode. `-flat` skips the headset.
- `AsmSetup.BuildQuest` (with `-buildTarget Android`) → `Builds/Quest/AssemblyViewer.apk`.
- Self-check: `AssemblyViewer.exe -asmCapture <dir>` saves `step_XX.png` for every step and
  `exploded.png`, then quits. Look at them before saying a change works.

## How it fits together
- `Assets/AssemblyStudio/AssemblyVR.cs`: the whole viewer (room, panel, XR start-up with desktop
  fallback, steps, input, capture mode).
- `Assets/AssemblyStudio/Editor/AsmSetup.cs`: setup and builds.
- Materials: glTF colours are mapped onto URP Lit (`CadMaterials`) instead of glTFast's shader
  graphs, which would each need their shader variants listed for builds.
- Coordinates: the pipeline works in CAD space (mm, Z up). glTF is Y up and metres, and glTFast
  mirrors X into Unity's left-handed space, so CAD (x, y, z) mm becomes Unity (-x, z, -y) / 1000.
