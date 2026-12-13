import numpy as np
import trimesh

from puzzlegen import validate as V
from puzzlegen.export import oriented, pack_plates


def test_single_piece_watertight(default_puzzle_topology):
    p = default_puzzle_topology
    f = p.topo.faces[10]
    pm = p._build_base(f, p.cfg.tolerance.clearance)
    m = trimesh.Trimesh(pm.vertices, pm.faces, process=False)
    assert m.is_watertight and m.is_winding_consistent and m.volume > 0


def test_small_puzzle_full_validation(small_built):
    rep = V.validate_puzzle(small_built, log=lambda *a: None)
    bad = [(c.name, c.scope, c.value, c.detail) for c in rep.failed]
    assert rep.ok, bad


def test_print_orientation(small_built):
    for f in small_built.topo.faces:
        om = oriented(small_built.pieces[f.id].mesh, f.axis, f.hint)
        assert abs(om.bounds[0][2]) < 1e-6
        # the visible outer face must point up: the area-weighted normal of the top surface is +Z
        n = om.face_normals
        assert (om.area_faces * n[:, 2]).sum() > -1e-6  # closed mesh -> ~0
        top = om.triangles_center[:, 2] > om.bounds[1][2] - 0.5
        a = om.area_faces[top]
        assert a[n[top, 2] > 0].sum() / a.sum() > 0.95


def test_plate_packing(small_built):
    items = [(f"p{f.number}", oriented(small_built.pieces[f.id].mesh, f.axis, f.hint)) for f in small_built.topo.faces]
    plates = pack_plates(items, (220, 220), 4)
    assert sum(len(p) for p in plates) == len(items)
    for pl in plates:
        for _, m in pl:
            assert m.bounds[0][0] >= -1e-6 and m.bounds[1][0] <= 220 + 1e-6
            assert m.bounds[1][1] <= 220 + 1e-6
        bbs = [m.bounds for _, m in pl]
        for i in range(len(bbs)):
            for j in range(i + 1, len(bbs)):
                a, b = bbs[i], bbs[j]
                assert (a[1][0] <= b[0][0] + 1e-6 or b[1][0] <= a[0][0] + 1e-6 or
                        a[1][1] <= b[0][1] + 1e-6 or b[1][1] <= a[0][1] + 1e-6)


def test_stand_and_calibration(small_built):
    from puzzlegen.calibration import build_calibration
    from puzzlegen.stand import build_stand
    rep = V.Report()
    st = build_stand(small_built)
    V.validate_stand(small_built, st, rep)
    cps = build_calibration(small_built)
    assert {c.region for c in cps} >= {"cylinder", "transition", "pole", "final_lock"}
    assert sorted({c.clearance for c in cps}) == [0.10, 0.15, 0.20, 0.25, 0.30, 0.35]
    V.validate_calibration(small_built, cps, rep)
    assert rep.ok, [(c.name, c.scope, c.value) for c in rep.failed]
