# FusionLook for FreeCAD

**FusionLook** makes FreeCAD 1.1 and 26.x look and feel like Autodesk Fusion. It is one add-on with no extra dependencies, and you can switch off or undo everything it changes.

![FusionLook overview](docs/model.png)

> FusionLook is an independent community project. It is not affiliated with or endorsed by Autodesk.
> "Fusion" is a trademark of Autodesk, Inc. FusionLook does not include any Autodesk icons or code.
> The icon set is original work.

## Features

### Toolbar and workspaces

- Application bar with `File ▾`, Save, Undo and Redo.
- `DESIGN ▾` workspace switcher (Design, Assembly, Render, Simulation, Manufacture, Drawing).
- Tabs SOLID / SURFACE / MESH / UTILITIES, plus a contextual SKETCH tab while you sketch.
- Grouped tools: CREATE ▾, MODIFY ▾, ASSEMBLE ▾, CONSTRUCT ▾, INSPECT ▾, INSERT ▾, SELECT ▾, and in the sketch tab CONSTRAINTS ▾, SNAP and FINISH SKETCH.
- Starting a 3D command while a sketch is open finishes the sketch first, as in Fusion.
- The classic toolbars and menu bar are tucked away. Every classic menu stays under `File ▾ › Classic menus`, and all shortcuts keep working.

### Sketching

- **Create Sketch**: the origin planes appear and you click a plane or a planar face. You can't start a sketch inside another sketch.
- **Snapping you can see**: as the mouse moves, the cursor jumps to end points, mid points, centres, the origin, projected geometry and (optionally) the grid. A blue marker shows the point before you click. Hold Ctrl to sketch freely.
- **Sketch Palette**: a compact panel with Construction, Look At, Sketch Grid, Snap to Grid, Snap to Points, Slice, the FreeCAD constraint/element lists on demand, and FINISH SKETCH.
- **Finite sketch grid** on the sketch plane instead of FreeCAD's endless grid.
- **Snaps to the model**: corners, edge mid points and circle centres of bodies in the sketch plane; the point is tied to the projected model element. A sketch on a face gets the face edges projected automatically.
- **Profiles like Fusion**: every closed region formed by sketch curves and projected edges is shaded while you sketch. Afterwards hover and click profiles in the canvas (Ctrl/Shift for more) and extrude just those.

![Sketch](docs/sketch.png)

### Modelling

- **Extrude**: one tool with Join / Cut / Intersect / New Body.
  - Drag the blue arrow in the canvas, or type into the value box next to it.
  - Extruding into the model switches to Cut automatically.
  - Only closed profiles are extruded, so open sketch lines are ignored.
- **Press Pull** (Q): extrude a selected face in or out.
- **Type the distance** right after pressing E: digits go to the value box, Enter = OK, Esc = Cancel.
- **Timeline**: drag the marker to roll back, drag features to reorder, right-click to edit, suppress or delete (or press Del).
- **Copy / paste** with Ctrl+C / Ctrl+V: bodies, sketches and sketch elements.
- **Window selection**: drag in empty canvas (left to right = fully inside, right to left = crossing).
- **Inspect > Interference** shows where bodies overlap.

![Extrude](docs/extrude.png)

### Timeline

- The feature history of the active body, with Fusion-style icons.
- Drag the marker and the model rolls back live.
- `⏮ ◀ ▶ ⏭` step through the history, and ▶ plays it back.
- Double-click a feature to edit it. Right-click it to rename, suppress, show/hide or roll the marker to it.

### Navigation and canvas

- **Mouse**
  - Middle button: pan.
  - Shift + middle button: orbit around the point under the cursor (a green dot marks it).
  - Wheel: zoom to the cursor. Rolling towards you zooms in, and this can be reversed.
  - Ctrl + Shift + middle button: zoom by dragging.
  - Double-click the middle button: fit all.
- **Marking menu** (right click): Sketch, Press Pull, Fillet, Hole, Delete, Move/Copy, Undo and Redo, plus an overflow list that includes FreeCAD's own context menu.
- **Toolbox** (S): search and run any command.
- **Navigation bar** at the bottom of the canvas: home, look at, zoom, fit, display settings, grid and snaps, viewports.
- **Layout grid**: a finite ground plate with a hard edge, the way Fusion shows it. The size follows the model, or you pick it.
- **Compact command dialogs**: the task panel becomes a narrow dialog on the right that is only as tall as its content.
- **Colours**: light blue on hover, blue on selection, satin grey parts, light gradient background, ViewCube-like navigation cube.

### Keyboard shortcuts (Fusion defaults)

| Key | Command | Key | Command |
|-----|---------|-----|---------|
| E | Extrude | L | Line |
| Q | Press Pull | R | 2-point rectangle |
| H | Hole | C | Center circle |
| F | Fillet | T | Trim |
| M | Move/Copy | O | Offset |
| A | Appearance | P | Project |
| I | Measure | X | Normal / Construction |
| S | Toolbox | D | Sketch dimension |

The FreeCAD shortcuts that used these keys (for example the single-letter constraint keys in the Sketcher) are backed up and come back when you switch the Fusion shortcuts off.

## Install

### Manually

1. Close FreeCAD.
2. Download this repository as ZIP (or `git clone` it).
3. Put the folder in FreeCAD's `Mod` folder and name it `FusionLook`:
   - Windows, FreeCAD 26.x: `%APPDATA%\FreeCAD\v26-3\Mod\FusionLook`
   - Windows, FreeCAD 1.1: `%APPDATA%\FreeCAD\v1-1\Mod\FusionLook`
   - Linux: `~/.local/share/FreeCAD/<version>/Mod/FusionLook`
   - macOS: `~/Library/Application Support/FreeCAD/<version>/Mod/FusionLook`
   - If you are unsure, run `App.getUserAppDataDir()` in FreeCAD's Python console. It prints the right folder.
4. Start FreeCAD.

### Addon Manager

Use *Tools › Addon Manager › Custom repositories* to add this repository's URL, then install FusionLook.

If FreeCAD Ribbon is installed, disable it so the two toolbars don't overlap.

## Settings

Everything is under the gear icon at the top right (also in the timeline). Each part can be switched on or off:

- toolbar, timeline, navigation bar, layout grid
- Fusion mouse, reverse zoom direction
- marking menu, Fusion shortcuts
- compact dialogs, property panel
- icons

Grid size, ground plate and snapping are in the grid button of the navigation bar. "Restore my previous mouse and colours" puts back every FreeCAD setting FusionLook changed, including shortcuts.

## Uninstall

1. Click gear › *Restore my previous mouse and colours*.
2. Close FreeCAD.
3. Delete the `FusionLook` folder.

## Compatibility

Tested with FreeCAD 1.1.3 and a FreeCAD 26.3 development build (Qt 6).

## License

MIT, see [LICENSE](LICENSE).
