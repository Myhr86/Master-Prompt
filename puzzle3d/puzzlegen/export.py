"""Export: individual / assembled / print-oriented / exploded meshes, build plates, stand, calibration.

All files are in millimetres.  Print orientation = the piece's insertion axis along +Z
(outer face up), resting on z = 0 and centred on the origin in XY.  Because every
connector wall is ruled parallel to (or close to) that axis, the knob walls print as
vertical walls with no overhang.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

import numpy as np
import trimesh

from .surface import make_frame

log = logging.getLogger("puzzlegen")


# ------------------------------------------------------------------ orientation
def print_transform(mesh: trimesh.Trimesh, axis, hint) -> np.ndarray:
    """4x4 transform: axis -> +Z, hint-ish -> +X, min z -> 0, XY bbox centred."""
    e1, e2, a = make_frame(axis, hint)
    T = np.eye(4)
    T[:3, :3] = np.vstack([e1, e2, a])
    V = np.asarray(mesh.vertices) @ T[:3, :3].T
    lo, hi = V.min(0), V.max(0)
    T[:3, 3] = [-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]]
    return T


def oriented(mesh: trimesh.Trimesh, axis, hint) -> trimesh.Trimesh:
    m = mesh.copy()
    m.apply_transform(print_transform(mesh, axis, hint))
    return m


def overhang_stats(m: trimesh.Trimesh, angle_deg=45.0) -> dict:
    """Area of downward-facing surface steeper than ``angle_deg`` from vertical (needs support)."""
    n = m.face_normals
    a = m.area_faces
    down = n[:, 2] < -np.cos(np.radians(90 - angle_deg))
    on_plate = m.triangles_center[:, 2] < 0.05
    return dict(overhang_area=float(a[down & ~on_plate].sum()), total_area=float(a.sum()),
                height=float(m.bounds[1][2]), plate_contact_area=float(a[on_plate & (n[:, 2] < -0.99)].sum()))


# ------------------------------------------------------------------ plates
def pack_plates(items: list[tuple[str, trimesh.Trimesh]], bed=(220, 220), gap=4.0):
    """Simple shelf packing of print-oriented meshes (sorted by depth) onto beds.

    Returns a list of plates; each plate is a list of (name, mesh translated into place).
    The plate origin is the bed corner (0, 0).
    """
    W, H = bed
    sized = []
    for name, m in items:
        ext = m.bounds[1] - m.bounds[0]
        # rotate 90° about Z if that lets it fit better on a shelf
        if ext[1] > ext[0]:
            m = m.copy()
            m.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [0, 0, 1]))
            ext = m.bounds[1] - m.bounds[0]
        if ext[0] > W or ext[1] > H:
            raise ValueError(f"{name} ({ext[0]:.0f}x{ext[1]:.0f} mm) does not fit the {W}x{H} bed")
        sized.append((name, m, ext))
    sized.sort(key=lambda t: -t[2][1])
    plates, cur = [], []
    x = y = shelf_h = 0.0
    for name, m, ext in sized:
        if x + ext[0] > W:
            x, y, shelf_h = 0.0, y + shelf_h + gap, 0.0
        if y + ext[1] > H:
            plates.append(cur)
            cur, x, y, shelf_h = [], 0.0, 0.0, 0.0
        mm = m.copy()
        mm.apply_translation([x - m.bounds[0][0], y - m.bounds[0][1], -m.bounds[0][2]])
        cur.append((name, mm))
        x += ext[0] + gap
        shelf_h = max(shelf_h, ext[1])
    if cur:
        plates.append(cur)
    return plates


def write_plate_3mf(plate, path: Path):
    scene = trimesh.Scene()
    for name, m in plate:
        scene.add_geometry(m, node_name=name, geom_name=name)
    path.write_bytes(scene.export(file_type="3mf"))


# ------------------------------------------------------------------ colours
PALETTE = np.array([[230, 159, 0], [86, 180, 233], [0, 158, 115], [240, 228, 66], [0, 114, 178],
                    [213, 94, 0], [204, 121, 167], [150, 150, 150]], dtype=np.uint8)


def coloured(m: trimesh.Trimesh, k: int) -> trimesh.Trimesh:
    mm = m.copy()
    rgba = np.r_[PALETTE[k % len(PALETTE)], 255].astype(np.uint8)
    mm.visual = trimesh.visual.ColorVisuals(mm, face_colors=np.tile(rgba, (len(mm.faces), 1)))
    return mm


# ------------------------------------------------------------------ STEP (optional)
def write_step_faceted(m: trimesh.Trimesh, path: Path) -> bool:
    """Faceted STEP via OpenCascade (one planar face per triangle).  Slow for big meshes."""
    try:
        from OCP.BRep import BRep_Builder
        from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace, BRepBuilderAPI_Sewing, \
            BRepBuilderAPI_MakeSolid
        from OCP.gp import gp_Pnt
        from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
        from OCP.TopoDS import TopoDS
    except ImportError:
        log.warning("OCP not installed; STEP export skipped")
        return False
    sew = BRepBuilderAPI_Sewing(1e-6)
    V = m.vertices
    for f in m.faces:
        poly = BRepBuilderAPI_MakePolygon(*(gp_Pnt(*map(float, V[i])) for i in f), True)
        sew.Add(BRepBuilderAPI_MakeFace(poly.Wire(), True).Face())
    sew.Perform()
    shell = TopoDS.Shell_s(sew.SewedShape())
    solid = BRepBuilderAPI_MakeSolid(shell).Solid()
    w = STEPControl_Writer()
    w.Transfer(solid, STEPControl_AsIs)
    return w.Write(str(path)) == 1


# ------------------------------------------------------------------ main export
def export_all(puzzle, out: Path, stand=None, coupons=None, formats=None, log_fn=print) -> dict:
    cfg = puzzle.cfg
    ec = cfg.export
    formats = set(formats or ec.formats)
    out.mkdir(parents=True, exist_ok=True)
    files: dict[str, list[str]] = {}

    def reg(group, p: Path):
        files.setdefault(group, []).append(str(p.relative_to(out)))

    faces = sorted(puzzle.topo.faces, key=lambda f: f.number)
    pa, pp = out / "pieces" / "assembled", out / "pieces" / "print"
    pa.mkdir(parents=True, exist_ok=True)
    pp.mkdir(parents=True, exist_ok=True)
    print_items, piece_info = [], []
    from .visualize import graph_colors
    gcol = graph_colors(puzzle)
    for f in faces:
        p = puzzle.pieces[f.id]
        nm = f"piece_{f.number:02d}"
        p.mesh.export(pa / f"{nm}.stl")
        reg("pieces_assembled_stl", pa / f"{nm}.stl")
        om = oriented(p.mesh, f.axis, f.hint)
        om.export(pp / f"{nm}.stl")
        reg("pieces_print_stl", pp / f"{nm}.stl")
        print_items.append((nm, om))
        oh = overhang_stats(om)
        ext = om.bounds[1] - om.bounds[0]
        piece_info.append(dict(number=f.number, id=f.id, row=f.row, kind=f.kind, order=f.order,
                               volume_mm3=round(float(p.mesh.volume), 1),
                               print_size_mm=[round(float(x), 1) for x in ext],
                               overhang_area_mm2=round(oh["overhang_area"], 1),
                               final=bool(f.id == puzzle.final_face.id)))

    # assembled / exploded
    allm = trimesh.util.concatenate([puzzle.pieces[f.id].mesh for f in faces])
    allm.export(out / "assembled.stl")
    reg("assembled", out / "assembled.stl")
    if "obj" in formats:
        allm.export(out / "assembled.obj")
        reg("assembled", out / "assembled.obj")
    explode = 0.35 * cfg.shape.diameter
    ex = []
    for f in faces:
        m = puzzle.pieces[f.id].mesh.copy()
        d = np.asarray(f.center, float)
        d = d / max(np.linalg.norm(d), 1e-9)
        m.apply_translation(d * explode)
        ex.append((f, m))
    trimesh.util.concatenate([m for _, m in ex]).export(out / "exploded.stl")
    reg("exploded", out / "exploded.stl")
    if "glb" in formats:
        sc = trimesh.Scene()
        for f in faces:
            sc.add_geometry(coloured(puzzle.pieces[f.id].mesh, gcol[f.id]), node_name=f"piece_{f.number:02d}")
        if stand is not None:
            sc.add_geometry(coloured(stand.mesh_assembled, 7), node_name="stand")
        (out / "assembled_colored.glb").write_bytes(sc.export(file_type="glb"))
        reg("assembled", out / "assembled_colored.glb")
        sc = trimesh.Scene()
        for f, m in ex:
            sc.add_geometry(coloured(m, gcol[f.id]), node_name=f"piece_{f.number:02d}")
        (out / "exploded_colored.glb").write_bytes(sc.export(file_type="glb"))
        reg("exploded", out / "exploded_colored.glb")

    # plates
    plates_dir = out / "plates"
    plates_dir.mkdir(exist_ok=True)
    plates = pack_plates(print_items, tuple(ec.bed_size), ec.plate_spacing)
    plate_info = []
    for i, pl in enumerate(plates, 1):
        nm = f"plate_{i:02d}"
        if "3mf" in formats:
            write_plate_3mf(pl, plates_dir / f"{nm}.3mf")
            reg("plates", plates_dir / f"{nm}.3mf")
        trimesh.util.concatenate([m for _, m in pl]).export(plates_dir / f"{nm}.stl")
        reg("plates", plates_dir / f"{nm}.stl")
        plate_info.append(dict(plate=nm, pieces=[n for n, _ in pl]))

    # stand
    if stand is not None:
        sd = out / "stand"
        sd.mkdir(exist_ok=True)
        stand.mesh_print.export(sd / "stand_print.stl")
        stand.mesh_assembled.export(sd / "stand_assembled.stl")
        reg("stand", sd / "stand_print.stl")
        reg("stand", sd / "stand_assembled.stl")
        if "3mf" in formats:
            write_plate_3mf([("stand", stand.mesh_print)], sd / "stand_print.3mf")
            reg("stand", sd / "stand_print.3mf")
        if ec.step:
            if write_step_faceted(stand.mesh_print, sd / "stand_print.step"):
                reg("stand", sd / "stand_print.step")

    # calibration
    cal_info = []
    if coupons:
        cd = out / "calibration"
        cd.mkdir(exist_ok=True)
        items = []
        for cp in coupons:
            om = oriented(cp.mesh, cp.axis, cp.hint)
            om.export(cd / f"{cp.name}.stl")
            reg("calibration", cd / f"{cp.name}.stl")
            items.append((cp.name, om))
            cal_info.append(dict(name=cp.name, region=cp.region, clearance_total_mm=cp.clearance,
                                 label=cp.label, **{k: str(v) for k, v in cp.info.items()}))
        for i, pl in enumerate(pack_plates(items, tuple(ec.bed_size), ec.plate_spacing), 1):
            if "3mf" in formats:
                write_plate_3mf(pl, cd / f"calibration_plate_{i:02d}.3mf")
                reg("calibration", cd / f"calibration_plate_{i:02d}.3mf")
            trimesh.util.concatenate([m for _, m in pl]).export(cd / f"calibration_plate_{i:02d}.stl")
            reg("calibration", cd / f"calibration_plate_{i:02d}.stl")

    cfg.save(out / "config.used.yaml")
    reg("config", out / "config.used.yaml")
    meta = dict(name=cfg.name, seed=cfg.seed, units="mm", shape=cfg.shape.type, height=cfg.shape.height,
                diameter=cfg.shape.diameter, shell=cfg.shell.thickness,
                clearance_total_mm=cfg.tolerance.clearance,
                clearance_convention="TOTAL gap between mating walls; each wall is offset by clearance/2",
                pieces=piece_info, plates=plate_info, calibration=cal_info,
                stand=(stand.info if stand is not None else None),
                assembly_order=[f.number for f in sorted(faces, key=lambda f: f.order)],
                final_piece=puzzle.final_face.number, repairs=puzzle.repairs, files=files)
    (out / "metadata.json").write_text(json.dumps(meta, indent=1, default=str), encoding="utf-8")
    log_fn(f"exported {sum(len(v) for v in files.values())} files to {out}")
    return meta
