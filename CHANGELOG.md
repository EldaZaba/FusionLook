# Changelog

## 2.3.0

- Dark UI theme -> dark canvas like Fusion's dark theme, with sketch colours, dimensions and grid that read on it; switches back automatically with a light theme.
- Panels no longer blink: FreeCAD re-lays out every overlay (Browser and command panel together) whenever a panel's saved size changes, and FusionLook wrote it on every content change. The saved size is now only a ceiling, written once; the idle command panel is collapsed instead of hidden.
- Extrude: type the distance straight away (digits typed over the canvas go to the value box), Enter = OK, Esc = Cancel.
- Home comes back when Open is cancelled (no empty window without a design).
- Timeline: the history marker always moves to the end after a new step (new sketches and planes no longer look rolled back); Delete in the right-click menu and with the Del key; Edit Profile Sketch.
- Profiles like Fusion: a sketch on a model face gets the face edges projected automatically; closed regions formed by sketch curves AND projected edges are shaded while sketching (a line across the face makes two profiles). After the sketch, hover and click profiles in the canvas (Ctrl/Shift adds more) and Extrude only those; during Extrude a click adds or removes a profile. A sketch whose own curves are not closed extrudes all its regions by default.
- Sketch snaps to the model: corners, edge mid points and circle centres of bodies lying in the sketch plane; a point placed there gets the model element projected and is tied to it (Fusion "auto project edges on reference").
- New tools from Fusion: Create > Rib (fills the gap between an open curve and the walls), Create > Web (thin walls along sketch curves), Create > Thread (modelled ISO metric thread on a shaft or in a hole, size suggested from the diameter), Inspect > Zebra Analysis and Draft Analysis. Rib and Web are an editable profile + Pad, Thread is a FreeCAD helix: everything stays parametric and on the timeline.
- Sketch snaps anywhere along model edges in the sketch plane too (the point is tied to the projected edge).
- Move/Copy in MODIFY with a new Move icon; new icons for Scale, Split Body, Align, Joint and the SURFACE, MESH and UTILITIES tools (all original artwork).
- Timeline: drag a feature to another place (dependencies are checked; the history is re-linked).
- Window selection: drag in empty canvas, left to right selects what is fully inside, right to left everything touched; a click on empty space clears the selection.
- Smoother: no housekeeping while a mouse button is held (orbit, pan, drag), the rest runs less often (about half the CPU time), snapping only measures points near the cursor.
- Copy and paste like Fusion: Ctrl+C / Ctrl+V on bodies (a full copy, then Move to place it, no dependency dialogs), sketches, sketch elements, and a copied sketch pasted into the open sketch.
- New Create Sketch icon (original artwork).
- Every PartDesign and Sketcher toolbar command is now in the ribbon, grouped like Fusion: Rectangle / Circle / Arc / Polygon / Ellipse / Slot / Spline / Conic Curve submenus, Project / Include, sketch Mirror and patterns, B-spline tools, all dimension types, Point on Object, constraint selection helpers.
- Solid tab: Press Pull and Scale in MODIFY, Split Body, Align, Physical Material, Change Parameters (variable sets, spreadsheets), Compute All; ASSEMBLE has Joints, Motion Links, Rigid Group, Ground, Motion Study, Exploded View and BOM from the Assembly workbench (no workbench switch); Selection Filters.
- Inspect > Interference: overlapping volume between bodies in red, see-through bodies, volume table, optional Create Bodies.
- Surface and Mesh tabs: Part split/join/compound tools, Mirror, Scale, Fillet, Chamfer, Project to Surface; mesh Remesh, Reduce, Plane Cut, Combine, Separate and analysis tools.
- Feature matrix FreeCAD / FusionLook / Fusion in FEATURES.md.
- Inspect: Curvature Map, Isocurve, Minimum Radius (asks for the radius) and Accessibility (from the top, hidden faces found by a ray test) analysis next to Zebra and Draft.
- Sketch: 3-Point Rectangle (Create > Rectangle).
- Redrawn Move icon (a part with four arrows in the model plane) and new icons for Rib, Web, Thread and every analysis.
- Move/Copy (M) works on sketches and other attached objects too (FreeCAD's transform refused them, and the only "Move" left was Move Object To Other Body, which fails with "dependencies in the source body"): X/Y along the sketch plane, Z along its normal, angle, Create Copy. Ctrl+V of a sketch opens it on the copy, like Fusion. In a sketch, M moves the selected curves (Move / Array); while a Sketcher tool runs, M stays the tool's mode switch.
- Fixed: pasting a sketch into the open sketch could freeze FreeCAD 26.x (the profile shading ran in the middle of a recompute). Housekeeping now never runs during a recompute or re-entrantly.
- README rewritten with screenshots; showcase model (3-inch FPV quad, every part a parametric PartDesign body) in docs/FPV_Frame_3in.FCStd, built by tools/showcase_model.py; tools/showcase_shots.py and tools/icon_sheet.py regenerate the pictures.

## 2.2.0

- Home screen instead of FreeCAD's start page: New Design, Open, Recent designs with thumbnails, Projects (folders) and Examples. The grid button in the top left corner (or File > Home) brings it back.
- Export dialog (File > Export, Utilities > Make, marking menu): STL / 3MF / OBJ / STEP / IGES / BREP, unit type, refinement Low / Medium / High / Custom (surface and normal deviation), binary or ASCII STL, triangle count.
- Sketch snapping like Fusion: with a drawing tool active the cursor snaps to the sketch grid (on by default) and to points, with a visible marker; snapped points land exactly on the grid.
- The sketch grid also shows on the model face you sketch on.
- Constrained Orbit (Fusion's default) for Shift + middle mouse: the horizon stays level; Free orbit is an option in the FusionLook menu.
- Document tabs show "Name*" while there are unsaved changes; they sit in the top bar like Fusion (+ for a new design), so the canvas starts right under the toolbar.
- Browser floats over the canvas (see-through, about 250 px wide, as tall as its content).
- Command panel on the right stays small: it no longer grows and shrinks when the mouse goes over it, and it is opaque like Fusion's dialogs.
- Loft (Create > Loft): click two or more faces or sketch profiles in order, even on different bodies; Join, Cut or New Body.
- Slightly tighter toolbar.

## 2.1.0

Fixes found while testing on Windows (FreeCAD 26.3, OpenDark theme):

- Sketch colours for the light canvas: blue under-constrained, black fully constrained, orange construction (dark themes drew white lines that vanished).
- No empty dark task panel on the right when no command runs; the Sketch Palette no longer stays behind after Finish Sketch.
- Task panel height follows its content (no clipped buttons, no sideways scrolling).
- Fusion keys survive commands that bring the same single-letter shortcut (F = Fillet works again).
- Extrude Join <-> Cut switch: the new feature always stays inside its body in the Browser.
- Readable extrude value box, hint bar no longer cut off, readable inactive ribbon tabs on dark themes.
- No Windows drop-shadow frame around the marking menu and toolbox; toolbox stays inside the window.
- Bigger origin planes while picking a sketch plane.
- Status bar shows "Fusion" navigation.
- No "Cannot find icon" notifications from the toolbox.
- Extrude: the model follows the arrow live while dragging (it used to update only after the drag).
- Extrude: a second OK/Cancel click can no longer undo a finished extrude.
- Sketch Palette is an opaque box with theme-matched text, readable in FreeCAD's transparent overlay.
- Only the origin planes and axes are enlarged while picking, not the origin point.
- New: FusionLook menu > Save Diagnostics Report (for bug reports).

## 2.0.0

- Fusion mouse navigation handled by FusionLook itself (no longer relies on FreeCAD's Revit style).
  - Orbit pivots on the point under the cursor and shows a green dot.
  - The wheel zooms to the cursor.
  - Double-clicking the middle button fits the view.
- Sketch magnet: visible snapping to end/mid/centre points, the origin, projected geometry and the grid, before you click.
- Finite layout grid with a hard edge. It also moves onto the sketch plane and replaces FreeCAD's endless sketch grid.
- Compact command dialogs (narrow, content-high task panel) and a Sketch Palette.
- Extrude:
  - in-canvas arrow and heads-up value box
  - Join / Cut / Intersect / New Body
  - automatic Cut when extruding into the model
  - only closed profiles are used
- Marking menu (right click) and Toolbox (S).
- Fusion keyboard shortcuts. The old shortcuts are backed up.
- Starting a 3D command while sketching finishes the sketch first. Create Sketch is disabled inside a sketch.
- New original flat icon set for the ribbon, menus and timeline.
- The property panel under the Browser is hidden by default (it can be switched back on).
- Works with FreeCAD 1.1 and 26.x task panel layouts.

## 1.1.0

- Finite layout grid with automatic size.
- Fusion-style Extrude with operations.
- Create Sketch by picking a plane or face.
- Live timeline dragging.
- Blue hover and selection colours.

## 1.0.0

- First version: ribbon toolbar, timeline, navigation bar, layout grid, Fusion preset.
