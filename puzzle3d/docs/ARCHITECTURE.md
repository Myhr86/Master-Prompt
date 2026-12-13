# Architecture and design decisions

## Module map

| Module | Responsibility |
|---|---|
| `config.py` | dataclass configuration, YAML load/save, `--set` overrides, config validation (e.g. knob undercut) |
| `shapes.py` | meridian profiles (capsule, sphere, ellipsoid, egg, rounded cylinder) and calibration regions |
| `surface.py` | `RevolutionSurface` (arc-length parameterisation, exact closest point, normals, offset-surface lift) and `Chart` (tangent-plane 2D chart) |
| `topology.py` | caps + rings layout, T-junctions, shared edges, loops, insertion axes, row tilts, assembly order, topology checks |
| `connectors.py` | per-edge connector curve (knob outline, jitter, wobble) and wall ruling directions |
| `mesher.py` | one piece → watertight triangle mesh (clearance offsets per depth level, chamfers, CDT faces, stitched walls) |
| `features.py` | Boolean features: recessed labels, pull boss, detents; manifold ↔ trimesh |
| `puzzle.py` | orchestration: edges, repair loop, pieces, features |
| `tolerances.py` | tolerance budget and printing guide |
| `validate.py` | all computational checks, insertion sweep, locking analysis, report (MD/JSON) |
| `stand.py` | faceted display stand with cradle and boss recess |
| `calibration.py` | clearance coupons cut from real edges + final-lock pair |
| `export.py` | print orientation, plates (3MF), STL/OBJ/GLB, optional STEP, metadata |
| `visualize.py`, `viewer/` | three.js viewer (single offline HTML), PNG renders, assembly map, connector diagrams |
| `assembly.py` | ASSEMBLY.md |
| `cli.py` | command line |

## Tool evaluation

* **CAD kernels (OpenCascade/CadQuery, build123d):** exact B-reps, STEP output, but Booleans and
  offsets on dozens of doubly-curved pieces with fine knob profiles are slow and fragile (sewing
  failures, tolerance issues), and per-wall *ruled direction* control is awkward.
* **OpenSCAD:** no access to the parameterisation needed for exact shared boundaries.
* **Chosen:** a custom mesh pipeline in Python. The surface is analytic (surface of revolution), so
  every point of every piece is constructed exactly on the outer/inner surfaces. Pieces are meshed
  directly as closed solids; only small decorative features use Booleans
  (**manifold3d**, guaranteed-manifold output). **triangle** (constrained Delaunay) meshes the faces,
  **shapely** does 2D outline logic, **trimesh** handles I/O, **rtree** the self-intersection broad
  phase, **three.js** the viewer. OpenCascade is optional (faceted STEP of the stand).

## Geometry

* The profile is sampled at 0.005 mm in arc length; closest points use a KD-tree plus tangent
  refinement (error ~1e-8 mm). The inner surface is the exact offset `sd = -thickness`.
* Each piece is designed in an orthographic tangent-plane chart along its insertion axis; points
  are lifted onto the exact surface (or offset) by Newton iteration along the axis.
* **Shared boundaries:** each edge is generated once (seeded by edge id), and both pieces use the
  same curve. Clearance is applied afterwards, symmetrically (`clearance/2` per wall), so
  connectors are complementary by construction.
* **Poles:** caps are single pieces, so there is no degenerate pole vertex or seam; the azimuth
  seam has no geometric meaning because edges are generated in 3D.

## Mechanics

**Insertion direction.** A piece cannot be "rotated" into a curved shell; it must translate.
Each piece has an insertion axis (≈ its outward surface normal). For each shared edge the piece
placed later (the *mover*) defines the wall direction in the knob zone: the wall is ruled parallel
to the mover's axis, so the mover translates straight in with zero interference and its knob's
undercut captures the earlier piece. Near corners walls blend back to the surface normal over a
ruling ramp (≥ 2 mm, ending ≥ 1.5 mm before the corner): on a convex shell, normal-ruled walls
converge inward, giving tapered seats — pieces cannot fall into the shell.

**Last piece of a ring.** On a cylinder all pieces of one row share nearly the same axis, so the
last piece inserted in a ring is held only by friction until the next ring is in place, and the
next ring would not lock it if its axis were identical. Rows are therefore tilted (toward the
unassembled pole only — that is the side where the insertion path is free) so that consecutive
rows differ by ≥ `min_axis_separation_deg` (15°). The locking analysis measures the resulting
lock engagement depth per piece.

**Final piece.** The last piece (opposite cap) has nothing placed after it, so it cannot be
captured geometrically. It is retained by spherical detent bumps (interference 0.18 mm) at its
knob tips engaging dimples in the neighbours (elastic snap, unverified physically), and carries a
pull boss hidden in the stand's recess for removal. Disassembly is the reverse order.

**Repair loop.** If meshing finds a narrow feature or self-intersection, the nearest connector is
flipped (knob ↔ socket), then re-rolled/shrunk, then removed, and the piece is rebuilt. All repairs
are logged in `metadata.json`.

## Validation philosophy

Checks are computed on the exported meshes themselves. Physical properties (fit, friction,
strength, snap force, durability) cannot be verified computationally and are reported as such.
Strict mode refuses to export geometry with any FAIL.

## Extending

* **New shape:** add a profile function in `shapes.py` returning `(rho(s), z(s))` samples from the
  bottom pole to the top pole (ρ = 0 at both ends), register it in `SHAPES`, and give
  `regions_for` its calibration positions. Everything else (topology, axes, connectors, meshing,
  validation, stand) is shape-agnostic.
* **New connector style:** change `knob_outline` in `connectors.py`; the outline must be a simple
  polygon with an undercut (validated in `config.validate`).
* **New features on pieces:** add a Boolean in `features.py` and apply it in
  `Puzzle.finish_pieces`; the validation runs on the result.
