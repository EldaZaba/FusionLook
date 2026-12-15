# FusionLook for FreeCAD

**FusionLook** makes FreeCAD 1.1 and 26.x look and work like Autodesk Fusion: ribbon, browser, timeline, marking menu, sketch profiles, Fusion mouse and shortcuts, and the Fusion tools FreeCAD was missing.
It is one add-on with no extra dependencies. Every change it makes can be switched off or undone.

![FusionLook with the showcase model, a 3-inch FPV quad](docs/hero.png)

<sub>The showcase model in the screenshots is a 3-inch FPV quad. Every part is a parametric PartDesign body. It is in [docs/FPV_Frame_3in.FCStd](docs/FPV_Frame_3in.FCStd).</sub>

> FusionLook is an independent community project. It is not affiliated with or endorsed by Autodesk.
> "Fusion" is a trademark of Autodesk, Inc. FusionLook contains no Autodesk icons or code: the whole icon set is original work.

**Contents:**
[Quick start](#quick-start) ·
[Tour](#tour) ·
[Feature list](#feature-list) ·
[Mouse and keys](#mouse-and-keys) ·
[Showcase model](#showcase-model) ·
[Install and update](#install-and-update) ·
[Settings](#settings) ·
[Uninstall](#uninstall) ·
[Feature matrix](FEATURES.md) ·
[Changelog](CHANGELOG.md)

## Quick start

1. Close FreeCAD.
2. Download this repository (**Code › Download ZIP**) and unpack it.
3. Copy the folder into FreeCAD's `Mod` folder and name it `FusionLook` (where that folder is: see [Install and update](#install-and-update)).
4. Start FreeCAD. The Home screen opens; click **New Design**.

## Tour

### Home

When FreeCAD starts you see a Home screen instead of the start page. It has New Design, Open, your recent designs with thumbnails, project folders and examples. The grid button at the top left (or *File › Home*) brings it back.

<img src="docs/home.png" alt="Home screen" width="640">

### Ribbon, browser and timeline

The toolbar works like Fusion's. A `DESIGN ▾` switcher picks the workspace, and the tabs SOLID / SURFACE / MESH / UTILITIES group the tools into CREATE, MODIFY, ASSEMBLE, CONSTRUCT, INSPECT, INSERT and SELECT.
The browser floats over the canvas on the left. The timeline runs along the bottom.
FusionLook follows the FreeCAD theme, and the canvas follows it too: dark UI gives a dark canvas, light UI a light one.

![Light theme](docs/hero-light.png)

### Sketching

**Create Sketch** shows the origin planes, and you click a plane or a planar face.

- **Projected edges.** A sketch on a face gets the face edges projected automatically.
- **Snapping.** The cursor snaps to end points, mid points, centres and the origin, and to corners, centres and any point along the model edges. A blue marker shows the snap before you click. A point placed on the model is tied to the projected element. Hold Ctrl to sketch freely.
- **Profiles.** Every closed region is shaded orange while you sketch, including regions closed by projected model edges. A line across a face makes two profiles.
- **Sketch Palette.** A panel with Construction, Look At, Sketch Grid, Snap, Slice and FINISH SKETCH.

![Sketch on a model face: projected edges, shaded profiles, snap marker](docs/sketch.png)

### Profiles and Extrude

After the sketch is finished, hover over profiles and click them in the canvas (Ctrl or Shift adds more). Then press **E**.

- **One tool.** Extrude does Join, Cut, Intersect and New Body. Going into the model switches to Cut automatically.
- **Setting the distance.** Drag the blue arrow, or start typing: the digits go into the value box next to the arrow. Enter means OK and Esc means Cancel.
- **Changing profiles.** During Extrude, a click adds or removes a profile.

![Extrude of one picked profile with the in-canvas value box](docs/extrude.png)

### Timeline

![Timeline](docs/timeline.png)

- The timeline shows the history of the active body with feature icons.
- Drag the marker and the model rolls back live. After every new step the marker moves to the end.
- Drag a feature to move it in the history. Dependencies are checked first.
- Double-click a feature to edit it. Right-click it to rename, suppress, show or hide, edit its profile sketch, roll back to it or delete it (Del works too).
- `⏮ ◀ ▶ ⏭` step through the history, and ▶ plays it back.

### Marking menu and Toolbox

Right-click in the canvas for the marking menu. It has Sketch, Press Pull, Fillet, Hole, Delete, Move/Copy, Undo and Redo, plus an overflow list that also contains FreeCAD's own context menu.
Press **S** for the Toolbox, which searches and runs any command.

| Marking menu | Toolbox (S) |
|---|---|
| ![Marking menu](docs/marking-menu.png) | ![Toolbox](docs/toolbox.png) |

### Inspect

Zebra, Curvature Map, Isocurve, Minimum Radius, Draft and Accessibility analysis are all in INSPECT. Each one is a toggle and draws over the model without changing the document.
Interference shows where bodies overlap.

| Zebra Analysis | Curvature Map Analysis |
|---|---|
| ![Zebra analysis](docs/zebra.png) | ![Curvature map](docs/curvature.png) |

### Export

*File › Export* (also *Utilities › Make* and the marking menu) exports to STL, 3MF, OBJ, STEP, IGES or BREP. You set the unit, the refinement (Low / Medium / High / Custom with surface and normal deviation) and binary or ASCII STL, and the dialog shows a live triangle count.

<img src="docs/export.png" alt="Export dialog" width="800">

### Icons

All icons are original flat artwork drawn in code (`FusionLookIcons.py`), in a consistent style:

- light grey solids;
- blue for new geometry;
- orange for removed material;
- green for added material.

![Icon set](docs/icons.png)

## Feature list

### Toolbar and workspaces

- The application bar has `File ▾`, Save, Undo and Redo. Document tabs sit in the top bar and show `Name*` when there are unsaved changes.
- The `DESIGN ▾` switcher offers Design, Assembly, Render, Simulation, Manufacture and Drawing.
- Tabs: SOLID / SURFACE / MESH / UTILITIES, plus a contextual SKETCH tab while you sketch.
- Every PartDesign and Sketcher toolbar command is in the ribbon, grouped like Fusion's. Assembly joints, motion study, exploded view and BOM are in ASSEMBLE, so you don't have to switch workbench.
- Starting a 3D command while a sketch is open finishes the sketch first.
- The classic toolbars and menu bar are tucked away. They stay under `File ▾ › Classic menus`, and all shortcuts keep working.

### Sketch

- Create Sketch on a plane or a face, with the face edges projected.
- Snapping to points, the grid and the model (corners, mid points, centres, any point on an edge). Snapped points are tied to the model.
- Shaded profiles while sketching, picked in the canvas afterwards.
- Create menu:
  - Line, Polyline;
  - Rectangle (2-point, **3-point**, center), Oblong;
  - Circle, Arc, Polygon, Ellipse, Slot, Spline, Conic, Point, Text.
- Mirror, patterns, Project / Include and Intersect.
- Fillet, Chamfer, Trim, Extend, Break, Offset, Move, Scale.
- All dimension and constraint types.
- Finite sketch grid; Sketch Palette.
- **Copy / paste** (Ctrl+C / Ctrl+V) of sketch elements, and of a whole sketch into the open sketch.

### Solid

- **CREATE**:
  - Extrude (Join / Cut / Intersect / New Body), Revolve, Sweep, Loft (click faces or profiles in order);
  - **Rib**, **Web**, Hole;
  - **Thread** (modelled ISO metric; the size is suggested from the diameter);
  - Pattern, Mirror, primitives.
- **MODIFY**:
  - Press Pull (Q), Fillet, Chamfer, Shell, Draft, Scale;
  - Combine, Split Body, Align;
  - **Move/Copy** (M): the transform triad for bodies; for sketches a distance, an angle and Create Copy;
  - Physical Material, Appearance, Change Parameters, Compute All.
- **Copy / paste** bodies and sketches with Ctrl+C / Ctrl+V: you get a full copy with no dependency dialogs, and Move/Copy opens on it so you can place it.
- Rib, Web and Thread are made from normal FreeCAD features (an editable profile plus a Pad, or a helix cut). They stay parametric and appear on the timeline.

### Inspect

- Measure, Mass Properties, Interference, Check Geometry, Section Analysis.
- Analyses, each a toggle:
  - **Zebra** — reflection stripes show how smoothly surfaces meet.
  - **Curvature Map** — blue is flat, then green and yellow, and red marks tight radii.
  - **Isocurve** — the U and V parameter lines of the curved faces.
  - **Minimum Radius** — red where the surface is tighter than a radius you enter (for example your smallest cutter), yellow close to it.
  - **Draft** — the draft angle against Z.
  - **Accessibility** — seen from the top; red faces point away or are hidden under other geometry.

### Canvas

- Layout grid: a finite ground plate with a hard edge, sized to the model or to a size you set.
- Window selection: drag in empty canvas. Left to right selects what is fully inside; right to left also selects what it crosses. Clicking empty space clears the selection.
- Command dialogs are compact, sit on the right and are only as tall as their content.
- Colours: light blue on hover and blue on selection. The navigation cube looks like a ViewCube.
- Navigation bar at the bottom of the canvas: home, look at, zoom, fit, display settings, grid and snaps, viewports.

### Surface, Mesh and Utilities

- **SURFACE**: Part Extrude, Revolve, Sweep, Loft, Patch (filling), Ruled Surface, Offset, Thicken, Extend, Split and Join.
- **MESH**: Insert, Repair, Remesh, Reduce, Plane Cut, Combine, Separate and Convert to BRep.
- **UTILITIES**: Make (export), scripts and macros, add-ins, preferences.

Everything is listed against Fusion and FreeCAD in the [feature matrix](FEATURES.md).

## Mouse and keys

**Mouse (Fusion navigation):**

- Middle button: pan.
- Shift + middle button: orbit around the point under the cursor (a green dot marks it). The horizon stays level.
- Wheel: zoom to the cursor. You can reverse the direction.
- Ctrl + Shift + middle button: zoom by dragging.
- Double-click the middle button: fit all.
- Right click: marking menu.

**Shortcuts (Fusion defaults):**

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
| Ctrl+C / Ctrl+V | Copy / Paste | Del | Delete (also on the timeline) |

Some FreeCAD shortcuts used these keys, for example the single-letter constraint keys in the Sketcher. Those are backed up, and they come back when you switch the Fusion shortcuts off.

## Showcase model

The showcase model is a 3-inch FPV quad, in the sub-250 g class. It has a carbon frame with slotted arms, aluminium standoffs, a top plate with a battery-strap slot, a flight-controller stack, a camera in a cage, four motors and props.

- Every part is a parametric PartDesign body built from sketches, pads, pockets, patterns, fillets and chamfers. The timeline and the browser therefore look like a real project.
- **Open it:** [docs/FPV_Frame_3in.FCStd](docs/FPV_Frame_3in.FCStd).
- **Build it from scratch** in FreeCAD's Python console:

  ```python
  exec(open("/path/to/Mod/FusionLook/tools/showcase_model.py").read()); build()
  ```

- **Regenerate the pictures in this README:** `tools/showcase_shots.py` (run inside FreeCAD) and `tools/icon_sheet.py` (icon sheet).

## Install and update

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

**To update:** close FreeCAD, delete the old `Mod/FusionLook` folder, and put the new one in its place. Replace the whole folder rather than single files, because the add-on is split over several modules (`FusionLookGui.py`, `FusionLookProfile.py`, `FusionLookFeatures.py`, `FusionLookIcons.py`, …).

### Addon Manager

Use *Tools › Addon Manager › Custom repositories* to add `https://github.com/EldaZaba/FusionLook`, then install FusionLook.

If FreeCAD Ribbon is installed, disable it so the two toolbars don't overlap.

## Settings

Everything is under the gear icon at the top right (also in the timeline). Each part can be switched on or off:

- toolbar, timeline, navigation bar, layout grid;
- Fusion mouse, reverse zoom direction;
- marking menu, Fusion shortcuts;
- compact dialogs, property panel;
- icons.

Grid size, ground plate and snapping are under the grid button of the navigation bar. *Restore my previous mouse and colours* puts back every FreeCAD setting FusionLook changed, including shortcuts.

## Uninstall

1. Click the gear icon, then *Restore my previous mouse and colours*.
2. Close FreeCAD.
3. Delete the `FusionLook` folder.

## Compatibility

FusionLook is tested with FreeCAD 1.1.3 and a FreeCAD 26.3 development build (Qt 6). It works on Windows, Linux and macOS.

## License

MIT, see [LICENSE](LICENSE).
