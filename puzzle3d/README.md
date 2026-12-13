# puzzlegen — parametric curved interlocking 3D jigsaw puzzles

Generates a hollow, self-supporting **capsule** (or sphere / ellipsoid / egg / rounded cylinder)
made of separate curved jigsaw pieces with real rounded knob-and-socket connectors, plus a
faceted display stand, a clearance calibration set, assembly instructions, an interactive
3D viewer and a validation report. Everything is driven by one YAML config and a seed:
the same config and seed always produce the same puzzle.

![assembled](examples/capsule_48/renders/01_assembled.png)

| Exploded (inside numbering) | Cross-section | Assembly (half done) |
|---|---|---|
| ![](examples/capsule_48/renders/04_exploded.png) | ![](examples/capsule_48/renders/05_cross_section.png) | ![](examples/capsule_48/renders/steps/step_05.png) |

> **Status:** geometry is computationally validated (watertight solids, zero interference,
> collision-free insertion paths, locking analysis, clearances; see
> [`examples/capsule_48/validation_report.md`](examples/capsule_48/validation_report.md)).
> **Physical fit, friction, knob strength and detent retention are UNVERIFIED until printed and
> tested.** Print the calibration set first.

## Install

Python ≥ 3.10.

```bash
cd puzzle3d
```

```bash
pip install -r requirements.txt
```

Optional:
* PNG renders of the viewer need **Node.js** and **Playwright** with Chromium
  (`npm i -g playwright && npx playwright install chromium`). Without them, use `--no-renders`;
  everything else still works and `viewer.html` opens in any browser.
* Faceted STEP export of the stand needs OpenCascade bindings (`pip install cadquery-ocp`) and
  `export.step: true`.

Run the commands from the `puzzle3d` directory (or `pip install -e .` and use the
`puzzlegen` command). The viewer template lives in `viewer/`, so use an editable install.

## Commands

Generate everything with the default 48-piece capsule (≈ 2 min):

```bash
python -m puzzlegen generate
```

Other configurations and overrides:

```bash
python -m puzzlegen generate -c configs/sphere_32.yaml
```

```bash
python -m puzzlegen generate --set tolerance.clearance=0.25 --set layout.target_pieces=36 --seed 12 -o output/my_capsule
```

| Command | What it does |
|---|---|
| `generate` | build, validate, export all files (pieces, plates, stand, calibration, viewer, renders, ASSEMBLY.md) |
| `calibration` | build and export only the calibration set (+ its validation) |
| `stand` | build and export only the display stand |
| `validate` | build and validate, write the report, no export |
| `viewer` | build and write only `viewer.html` |
| `info` | layout, axis tilts and tolerance budget, no meshing (instant) |

Flags: `-c/--config`, `-o/--out` (default `output/<name>`), `-s/--set key=value` (repeatable),
`--seed`, `--fast` (skip self-intersection / insertion / locking passes), `--no-renders`,
`--force` (export even when validation fails), `-v`.

**Strict mode** (`validation.strict: true`, default): if any validation check FAILs, no geometry
is exported; only the report is written. Exit code is non-zero.

Tests (≈ 90 s):

```bash
python -m pytest -q tests
```

## Output

```
output/capsule_48/
  pieces/assembled/piece_NN.stl   each piece in assembled position
  pieces/print/piece_NN.stl       each piece in print orientation (insertion axis = +Z, on z=0)
  plates/plate_NN.3mf|.stl        print-oriented pieces packed on the bed (bed_size)
  assembled.stl / .obj            whole puzzle
  assembled_colored.glb           colour-coded puzzle + stand
  exploded.stl / exploded_colored.glb
  stand/stand_print.stl|.3mf      stand, print orientation (no supports)
  stand/stand_assembled.stl       stand in puzzle coordinates
  calibration/*.stl, calibration_plate_NN.3mf
  viewer.html                     interactive viewer (offline, single file)
  renders/*.png, renders/steps/   views and assembly-sequence images
  assembly_map.png|svg            unrolled numbered piece map
  connector_detail.png, wall_profile_detail.png
  ASSEMBLY.md                     assembly and disassembly instructions
  validation_report.md|json       every check with value and limit
  metadata.json                   piece list, print sizes, plates, order, files
  config.used.yaml                exact config (regenerates the identical puzzle)
```

All files are in **millimetres**.

## Configuration

Every key has a default (see `puzzlegen/config.py`; `configs/capsule_48.yaml` lists all of them).
A config file only needs the keys you change:

```yaml
name: capsule_60
seed: 21
shape: {type: capsule, height: 150, diameter: 90}     # capsule|sphere|ellipsoid|egg|rounded_cylinder
shell: {thickness: 2.4}
layout:
  target_pieces: 60           # automatic rows/columns; or give `columns: [6, 9, 9, 9, 6]`
  assembly_start: top         # first piece = this cap; the opposite cap is the final locking piece
  min_axis_separation_deg: 15
connector:
  neck_width: 4.6
  head_diameter: 7.4
  depth: 8.6
  position_jitter: 0.07       # randomisation (seeded)
  size_jitter: 0.06
  skew_jitter_deg: 7
tolerance:
  clearance: 0.20             # TOTAL gap between mating walls (each wall offset clearance/2)
  chamfer_outer: 0.30
  chamfer_inner: 0.35         # also elephant's-foot relief
  min_feature: 2.6
numbering: {enabled: true, text_height: 6, depth: 0.45, arrow: true}
final_piece: {pull_boss: true, detents: true, detent_interference: 0.18}
stand: {facets: 8, height: 26}
calibration: {clearances: [0.10, 0.15, 0.20, 0.25, 0.30, 0.35]}
export: {formats: [stl, 3mf, glb], bed_size: [220, 220]}
```

### Clearance convention

`tolerance.clearance` is the **total** gap between two mating walls. Each piece's wall is
offset by `clearance / 2`. The calibration coupons are labelled with the total gap in
hundredths of a millimetre (e.g. `C20A` = cylinder region, 0.20 mm, side A).

## Printing

* **Orientation:** the print STLs/plates are already oriented: outer (visible) face up, the
  piece's insertion axis vertical. Connector walls are parallel to that axis, so the knobs print
  as vertical walls with clean profiles.
* **Supports:** tree/organic supports from the build plate; they touch only the hidden inner face.
* 0.4 mm nozzle, 0.12–0.16 mm layers, 3 perimeters, brim 3–5 mm, PLA+ or PETG.
* Elephant's foot: the inner edge chamfer relieves it; keep slicer compensation at 0–0.1 mm,
  XY compensation 0 (tune with the calibration set instead).
* The stand prints upright without supports.

### Calibration set (print this first)

| Coupon | Region | What it tests |
|---|---|---|
| `Cxx_A/B` | straight cylinder | real connector from the cylinder band |
| `Txx_A/B` | cylinder→hemisphere transition | connector on changing curvature |
| `Pxx_A/B` | polar cap | connector at the pole cap rim |
| `Lxx_cap/collar` | final locking piece | the real final cap with detents and pull boss, and a collar cut from its neighbours |

`xx` = total clearance ×100 (10, 15, 20, 25, 30, 35). Each pair is the exact real edge geometry
of the puzzle, slid together along the real insertion axis. Choose the smallest clearance that
slides together by hand without force and without wobble, then set `tolerance.clearance` and
regenerate. For the `L` pair, the cap should click into the collar and stay put when inverted.

## How it works (short)

1. **Surface of revolution** parameterised by meridian arc length — exact closest points and
   offset surfaces (no polygonal approximation of the shape).
2. **Topology:** a cap at each pole and rings of pieces in between, sized for equal area and
   square-ish pieces; T-junctions between rings; every edge stored once and shared by its two
   pieces (connectors are complementary by construction).
3. **Connectors:** classic knob outline (neck, head, fillets) with seeded jitter, knob/socket
   assignment so every piece has both.
4. **Directional walls (the mechanical core):** within a knob, each shared wall is ruled parallel
   to the insertion axis of the piece placed *later*, so it slides straight in with zero
   interference while the earlier piece is captured; near piece corners walls follow the surface
   normal, forming tapered seats that stop pieces from falling inward. Ring rows are tilted so
   consecutive rows have different insertion axes (≥ 15°), which locks the last piece of each ring.
5. **Meshing:** per-piece constrained Delaunay triangulation of the outer/inner faces in a tangent
   chart, exact clearance offsets per depth level, chamfers, stitched walls → watertight solids.
   Numbers are recessed with exact Boolean ops (manifold3d).
6. **Validation:** see below. An automatic repair loop flips, re-rolls, shrinks or removes a
   connector when it would create a thin or self-intersecting feature.

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for details and design decisions.

## Validation

Computational checks (each one in the report with value and limit): watertight, consistent
winding, outward orientation, single body, genus, degenerate triangles, shortest edge, duplicate
vertices/faces, self-intersections, manifold-kernel acceptance, topology (Euler, shared edges),
connector pairing, minimum feature widths, wall thickness, label depth, interference between all
neighbouring pieces, minimum and distribution of gaps, coverage of the shell volume, overall
dimensions, outer faces on the exact surface, **insertion path sweep** of every piece in
assembly order, **locking analysis** (outward pull-out blocked, tangential movement blocked,
lock engagement depth), stand fit, calibration pair clearances.

Not computationally verifiable and therefore **unverified**: real-world fit and friction,
knob neck strength, layer adhesion, detent snap force, durability over repeated assembly.

## Troubleshooting

| Problem | Fix |
|---|---|
| `strict mode: geometry NOT exported` | read `validation_report.md` (FAIL rows). Try another `--seed`, fewer pieces, or larger `shape` size; `--force` exports anyway. |
| Many "connector repairs" in the log | normal for small or strongly curved pieces; repairs are recorded in `metadata.json`. Reduce `connector.depth`/`head_diameter` or `target_pieces` if pieces lose most knobs. |
| `config error: ... undercut` | the knob head must be wider than the neck by enough to lock; increase `head_diameter` or reduce `neck_width`. |
| Pieces too tight / loose | print the calibration set and adjust `tolerance.clearance`. |
| Final cap falls out / too stiff | adjust `final_piece.detent_interference` (0.10–0.30). |
| `renders skipped` | Node/Playwright missing — use `--no-renders`, open `viewer.html` directly. |
| Piece does not fit the bed | increase `export.bed_size` or the piece count. |
| Labels small (WARN) | pieces are small; reduce `numbering.text_height` or the piece count. |
