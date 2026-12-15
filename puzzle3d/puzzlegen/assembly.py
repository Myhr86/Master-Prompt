"""Assembly instructions (Markdown) generated from the topology and validation results."""
from __future__ import annotations

from pathlib import Path

from .tolerances import PRINT_GUIDE


def row_groups(puzzle):
    """Assembly steps grouped by row, in assembly order: [(title, [faces])]."""
    topo = puzzle.topo
    groups, cur, cur_row = [], [], None
    for f in topo.by_order:
        key = (f.kind, f.row)
        if key != cur_row and cur:
            groups.append(cur)
            cur = []
        cur_row = key
        cur.append(f)
    if cur:
        groups.append(cur)
    out = []
    nrows = len(topo.columns)
    for g in groups:
        f = g[0]
        if f.kind == "cap":
            title = ("Final piece — " if f.id == puzzle.final_face.id else "Start — ") + \
                    ("top cap" if f.row == nrows else "bottom cap")
        else:
            title = f"Ring {nrows - f.row} from the top" if puzzle.cfg.layout.assembly_start == "top" \
                else f"Ring {f.row + 1} from the bottom"
        out.append((title, g))
    return out


def sequence_presets(puzzle):
    """Viewer presets (for renders) showing the state after each assembly group."""
    pres, n = [], 0
    for i, (title, g) in enumerate(row_groups(puzzle), 1):
        n += len(g)
        view = "iso_up" if n <= len(puzzle.topo.faces) // 2 else "iso_down"
        pres.append(dict(name=f"step_{i:02d}", hash=f"seq={n}&color=sequence&labels=1&stand=0&view={view}",
                         hideUi=True, w=800, h=700, title=title, count=n))
    return pres


def write_assembly_md(puzzle, path: Path, report=None, images: dict | None = None, stand=None):
    cfg = puzzle.cfg
    topo = puzzle.topo
    images = images or {}
    ff = puzzle.final_face
    nb = {f.id: sorted(topo.faces[o].number for o in topo.neighbors(f.id)) for f in topo.faces}
    start = "top" if cfg.layout.assembly_start == "top" else "bottom"
    other = "bottom" if start == "top" else "top"
    L = [f"# Assembly instructions — {cfg.name}", "",
         f"{len(topo.faces)} pieces · {cfg.shape.type} {cfg.shape.diameter:g} × {cfg.shape.height:g} mm · "
         f"shell {cfg.shell.thickness:g} mm · clearance {cfg.tolerance.clearance:.2f} mm (total gap) · seed {cfg.seed}",
         "", "## How the puzzle works", "",
         "* Every piece has a number (and an arrow) engraved on its **inside** face. Numbers give the assembly "
         f"order; the arrow points toward the **{start}** of the capsule.",
         "* Each piece slides into place **from the outside, moving inward along one fixed direction** "
         "(its insertion axis).  The connector walls are shaped parallel to that direction, so a piece "
         "never has to bend or be forced — if you feel resistance, the piece is tilted.",
         "* Pieces placed later lock the earlier ones: once its neighbours are in, a piece can no longer "
         "move outward.  Pieces cannot fall inward because the outer edges of every piece overhang "
         "their neighbours slightly (tapered seats).",
         f"* Assembly starts with the {start} cap (#1) and proceeds ring by ring toward the {other}. "
         f"The {other} cap (#{ff.number}) is the **final locking piece**; it is retained by small snap "
         "detents and is hidden by the stand.", ""]
    if "assembly_map" in images:
        L += [f"![Assembly map]({images['assembly_map']})", "",
              "*Unrolled map: rings (centre) and the two caps (sides), with piece numbers.*", ""]
    L += ["## Steps", ""]
    for i, (title, g) in enumerate(row_groups(puzzle), 1):
        L += [f"### Step {i}: {title}", ""]
        f0 = g[0]
        if f0.kind == "ring":
            tilt = topo.row_tilt_deg.get(f0.row, 0.0) if hasattr(topo, "row_tilt_deg") else 0.0
            L += [f"Pieces {g[0].number}–{g[-1].number}, in numerical order around the ring "
                  f"(each next piece sits beside the previous one).  Push each piece straight in, "
                  f"perpendicular to the surface" + (f", tilted about {tilt:.0f}° toward the {other}" if tilt > 0.5
                                                       else "") + ".", ""]
            if len(g) > 1:
                L += [f"The last piece of the ring (#{g[-1].number}) drops in between two placed neighbours; "
                      "it is held by friction until the next ring locks it.", ""]
        elif f0.id == ff.id:
            L += [f"Insert the final cap #{ff.number} straight in along the capsule axis until the detents "
                  "click.  The pull boss on its outside is the handle; it sits in the stand's recess.", ""]
        else:
            L += ["Hold the cap with its inside facing you; it is the foundation for the first ring.", ""]
        L += ["| Piece | Neighbours |", "|---|---|"]
        for f in g:
            L.append(f"| **#{f.number}** | {', '.join('#' + str(n) for n in nb[f.id])} |")
        L.append("")
        key = f"step_{i:02d}"
        if key in images:
            L += [f"![After step {i}]({images[key]})", ""]
    L += ["## Disassembly", "",
          f"1. Lift the puzzle off the stand. Grip the pull boss of #{ff.number} and pull it straight out along "
          "the capsule axis (a firm pull overcomes the detents).",
          "2. Remove the remaining pieces in **reverse numerical order**, each straight outward.", "",
          "## Tolerances", "",
          f"* Clearance {cfg.tolerance.clearance:.2f} mm is the **total** gap between two mating walls "
          f"(each wall is offset by {cfg.tolerance.clearance / 2:.3f} mm).",
          f"* Outer-edge chamfer {cfg.tolerance.chamfer_outer:g} mm, inner-edge chamfer "
          f"{cfg.tolerance.chamfer_inner:g} mm (elephant's-foot relief).",
          f"* Final-piece detent interference {cfg.final_piece.detent_interference:g} mm.",
          "* Print the calibration set first and set `tolerance.clearance` to the smallest value whose "
          "coupons slide together by hand without force.", "",
          "## Printing", ""]
    for k, v in PRINT_GUIDE.items():
        L.append(f"* **{k.replace('_', ' ')}**: {v}")
    L.append("")
    if report is not None:
        L += ["## Verification status", "",
              f"Computational validation: **{'PASS' if report.ok else 'FAIL'}** {report.counts()} — see "
              "`validation_report.md`.", "",
              "**Physical fit, friction, knob strength and detent retention are UNVERIFIED until printed "
              "and tested.**", ""]
    path.write_text("\n".join(L) + "\n", encoding="utf-8")
    return path
