# Feature matrix: Fusion vs. FusionLook (FreeCAD)

FusionLook changes how FreeCAD looks and works. It does not add a new geometry kernel, so a Fusion
tool works in FusionLook only if FreeCAD (or one of its bundled workbenches) can do the job.

Legend: **✓** available in the FusionLook ribbon · **◐** possible, but works differently or only
partly · **✗** FreeCAD has no equivalent yet

## Nothing from FreeCAD is lost

- Every command from the PartDesign and Sketcher toolbars is in the ribbon (checked by an automated
  test against the toolbars of the running FreeCAD).
- The complete classic menu bar is still there: **File ▾ > Classic menus**.
- All keyboard shortcuts keep working (the menu bar is only collapsed, not removed).
- **S** (toolbox) searches and runs any command.
- Every other workbench: **DESIGN ▾ > All workbenches**.
- Every part of FusionLook can be switched off in its settings menu (gear, top right); the classic toolbars, menus, mouse and colours come back.

## Design > Solid

| Fusion | FusionLook / FreeCAD | |
|---|---|---|
| Create Sketch | Create Sketch (click a plane or face) | ✓ |
| Extrude (Join / Cut / Intersect / New Body) | Extrude with live drag | ✓ |
| Revolve, Sweep | PartDesign Revolution, Additive Pipe | ✓ |
| Loft | Loft (click faces or profiles in order) | ✓ |
| Rib, Web | Rib, Web (profile + Pad, editable) | ✓ |
| Emboss | – (sketch text can be extruded) | ◐ |
| Hole, Thread | Hole (with modelled threads), Thread (modelled ISO metric, shafts and holes) | ✓ |
| Box, Cylinder, Sphere, Torus, Coil | PartDesign primitives, Additive Helix | ✓ |
| Pipe | Additive Pipe with a circle profile | ◐ |
| Rectangular / Circular Pattern | Linear Pattern, Polar Pattern, MultiTransform | ✓ |
| Pattern on Path, Geometric Pattern | – (Draft PathArray in Draft workbench) | ◐ |
| Mirror | Mirrored | ✓ |
| Thicken, Boundary Fill | Part Thickness / Offset; Boolean Fragments + Compound Filter | ◐ |
| Create Form (T-Splines) | – | ✗ |
| Press Pull | Press Pull (extrudes the selected face in or out) | ◐ |
| Fillet, Chamfer, Shell, Draft | Fillet, Chamfer, Thickness, Draft | ✓ |
| Scale | Part Scale | ✓ |
| Combine | Boolean | ✓ |
| Offset Face | Press Pull on a face (adds or removes material behind it) | ◐ |
| Replace Face, Split Face, Silhouette Split | – | ✗ |
| Split Body | Slice, Slice Apart, Boolean Fragments | ✓ |
| Move/Copy (bodies, sketches, Create Copy), Align | Move/Copy (transform triad for bodies, offset and copy for sketches), Placement, Alignment | ✓ |
| Physical Material, Appearance | Set Material, Set Appearance, colour per face | ✓ |
| Change Parameters | Variable Set, Spreadsheet, expressions in every field | ✓ |
| Compute All | Refresh | ✓ |
| New Component | Body / Part | ✓ |
| Joint, Rigid Group, Ground, Motion Link | Assembly joints (fixed, revolute, slider, cylindrical, ball, distance, gears, belt, rack, screw…) | ✓ |
| As-built Joint, Joint Origin | – | ✗ |
| Motion Study, Exploded view, BOM | Assembly Simulation, Exploded View, BOM | ✓ |
| Construct planes / axes / points (19 tools) | Datum Plane / Line / Point with attachment modes (offset, angle, tangent, midplane, 3 points…) | ✓ |
| Measure, Center of Mass | Measure, Mass Properties | ✓ |
| Interference | Interference | ✓ |
| Section Analysis | Section Cut, Clipping Plane | ✓ |
| Zebra, Draft Analysis | Zebra Analysis, Draft Analysis | ✓ |
| Curvature Map, Isocurve, Minimum Radius Analysis | Curvature Map, Isocurve and Minimum Radius Analysis | ✓ |
| Accessibility Analysis | Accessibility Analysis (seen from +Z, hidden faces found by ray test) | ◐ |
| Curvature Comb | B-spline curvature comb in sketches | ◐ |
| Display Component Colors | Random colour | ✓ |
| Insert Derive | SubShapeBinder | ✓ |
| Insert Mesh, SVG, DXF, STEP… | Import | ✓ |
| Canvas, Decal | Image plane (Image module, if installed) | ◐ |
| McMaster-Carr / manufacturer parts | – (Fasteners / Parts Library add-ons) | ◐ |
| Window / crossing selection (drag in empty canvas) | Window and crossing selection | ✓ |
| Freeform / Paint select | Box selection, element box selection, selection filters | ◐ |

## Sketch

| Fusion | FusionLook / FreeCAD | |
|---|---|---|
| Line, Rectangle (2-point, center, rounded) | Line, Polyline, Rectangle, Centered, Rounded | ✓ |
| 3-point rectangle | 3-Point Rectangle (rectangle tool in its 3-corner mode) | ✓ |
| Circle (center, 3-point) | Circle, 3-point circle | ✓ |
| Circle 2-point, 2-tangent, 3-tangent | draw + constraints | ◐ |
| Arc (3-point, center, tangent) | Arc, 3-point arc, polyline tangent mode | ✓ |
| Polygon | Triangle … Octagon, regular polygon | ✓ |
| Ellipse | Ellipse (center, 3 points), elliptical arc | ✓ |
| Slot (center-to-center, arc slots) | Slot, Arc Slot | ✓ |
| Slot (overall, center point) | – | ◐ |
| Spline (fit point, control point) | B-spline by interpolation, B-spline (also periodic) | ✓ |
| Conic Curve | hyperbolic and parabolic arcs (no rho value) | ◐ |
| Point, Text | Point, Text | ✓ |
| Mirror, Circular / Rectangular Pattern | Symmetry, Rotate (polar copies), Rectangular Array | ✓ |
| Project / Include, Intersect | Projection / External, Intersection, Carbon Copy | ✓ |
| Sketch on a face projects its edges | automatic | ✓ |
| Auto project edges on reference (snap to model corners, mid points, centres) | automatic, point tied to the projected element | ✓ |
| Snap to a point anywhere on a model edge | yes, tied to the projected edge | ✓ |
| Profiles: closed regions incl. projected geometry, shaded, pick to extrude | Profiles shaded while sketching, hover/click in the canvas, Extrude adds/removes profiles | ✓ |
| Project to Surface | Part Projection on Surface (outside the sketch) | ◐ |
| Sketch Dimension (all kinds) | Dimension, horizontal, vertical, radius, diameter, angle, lock | ✓ |
| Fillet, Chamfer, Trim, Extend, Break, Offset, Scale, Move/Copy | all present | ✓ |
| Coincident, Collinear, Concentric, Midpoint, Fix, Parallel, Perpendicular, Horizontal / Vertical, Tangent, Equal, Symmetric | Coincident (also concentric), Point on Object, Block / Lock, … | ✓ |
| Smooth (G2), Curvature | – | ✗ |
| Sketch Palette (Look At, Slice, grid, snap, constraints) | Sketch Palette | ✓ |

## Surface and Mesh

| Fusion | FusionLook / FreeCAD | |
|---|---|---|
| Extrude, Revolve, Sweep, Loft, Patch, Ruled | Part Extrude, Revolve, Sweep, Loft, Surface Filling, Ruled Surface | ✓ |
| Offset, Thicken, Extend, Stitch / Unstitch, Trim | Offset, Thickness, Extend Face, Make Solid, Slice | ◐ |
| Insert Mesh, Tessellate | Mesh Import, Mesh from shape | ✓ |
| Repair, Remesh, Reduce, Smooth | Evaluate & repair, Remesh (Gmsh), Decimate, Smooth | ✓ |
| Plane Cut, Combine, Separate, Reverse Normal | Trim by plane, Union/Difference/Intersection, Split components, Flip normals | ✓ |
| Convert Mesh (to BRep) | Shape from Mesh | ✓ |

## Interface

| Fusion | FusionLook | |
|---|---|---|
| Home / Data panel with projects | Home screen (local files and folders) | ◐ |
| Toolbar tabs, workspaces | Ribbon with SOLID / SURFACE / MESH / UTILITIES, DESIGN ▾ switcher | ✓ |
| Timeline | Timeline with rollback, drag to reorder, delete, suppress, edit | ✓ |
| Copy / Paste (Ctrl+C / Ctrl+V) | bodies, sketches, sketch elements, sketch into sketch | ✓ |
| Browser | Floating, see-through Browser | ✓ |
| ViewCube, navigation bar | NaviCube, bottom navigation bar | ✓ |
| Marking menu, S toolbox | Marking menu, S toolbox with search | ✓ |
| Fusion mouse and keys | Fusion navigation (constrained orbit), Fusion shortcuts | ✓ |
| Unsaved marker in tab | "Name*" | ✓ |
| Export with mesh refinement | Export dialog (STL, 3MF, OBJ, STEP, IGES, BREP) | ✓ |
| Light and dark theme | follows the FreeCAD theme, canvas included | ✓ |
| Drawing, Manufacture, Simulation workspaces | TechDraw, CAM, FEM | ✓ |
| Render | Render add-on | ◐ |
| Generative Design, Electronics, Cloud collaboration | – | ✗ |
