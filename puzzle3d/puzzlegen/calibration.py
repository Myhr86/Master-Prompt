"""Calibration (tolerance test) set.

Coupons are cut from REAL edges of the generated puzzle, so they reproduce the
exact knob shape, wall rulings, curvature and print orientation of the pieces
they stand for:

  C  cylinder / middle section     (meridian edge near the equator)
  T  transition to the rounded end (edge closest to the curvature change)
  P  pole / highest curvature      (edge on the rim of the START cap)
  L  final-piece locking mechanism (the actual final cap + a collar cut from its
     neighbours, with detents and pull boss)

Each coupon pair is generated for every clearance value.  Labels (recessed on
the inside):  <region letter><clearance in 1/100 mm>, e.g. "C15" = cylinder
region, 0.15 mm total gap.  The A/B side is engraved as a small suffix.

Clearance values are TOTAL mating gaps (each wall offset by half).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

import numpy as np
import trimesh

from . import features as feat
from .mesher import LoopInput, MeshError, build_piece
from .shapes import regions_for
from .surface import Chart

log = logging.getLogger("puzzlegen")


@dataclass
class Coupon:
    name: str              # e.g. C15_A
    region: str
    clearance: float
    mesh: trimesh.Trimesh
    axis: np.ndarray       # print / insertion axis
    center: np.ndarray
    hint: np.ndarray
    label: str
    info: dict = field(default_factory=dict)


def _line(chart: Chart, a2, b2, spacing=0.4):
    n = max(2, int(np.ceil(np.linalg.norm(np.asarray(b2) - np.asarray(a2)) / spacing)) + 1)
    t = np.linspace(0, 1, n)[:, None]
    uv = (1 - t) * np.asarray(a2) + t * np.asarray(b2)
    return chart.lift(uv, 0.0)


def _normals(surf, P):
    return surf.closest(P)[3]


def _orient(loop: LoopInput, chart: Chart, ccw: bool) -> LoopInput:
    P = np.vstack([s[0][:-1] for s in loop.segments])
    uv = chart.project(P)
    area = 0.5 * np.sum(uv[:, 0] * np.roll(uv[:, 1], -1) - np.roll(uv[:, 0], -1) * uv[:, 1])
    if (area > 0) == ccw:
        return loop
    return LoopInput([(P_[::-1], W_[::-1]) for P_, W_ in reversed(loop.segments)], loop.is_hole)


def pick_edges(puzzle) -> dict[str, list[int]]:
    """Ranked candidate knob edges per region (best match first)."""
    surf, topo = puzzle.surf, puzzle.topo
    reg = regions_for(puzzle.cfg.shape, surf)
    out = {}
    knob = [ec for ec in puzzle.edges.values() if ec.has_knob]
    mids = {ec.edge_id: surf.closest(ec.pts[len(ec.pts) // 2][None])[0][0] for ec in knob}
    mer = [ec for ec in knob if topo.edges[ec.edge_id].kind == "mer"]
    if "cylinder" in reg:
        out["cylinder"] = [ec.edge_id for ec in sorted(mer or knob, key=lambda ec: abs(mids[ec.edge_id] - reg["cylinder"]))]
    if "transition" in reg:
        out["transition"] = [ec.edge_id for ec in sorted(knob, key=lambda ec: abs(mids[ec.edge_id] - reg["transition"]))]
    start = min(topo.faces, key=lambda f: f.order)
    final = max(topo.faces, key=lambda f: f.order)
    cap_edges = [eid for f in (start, final) for eid, _ in f.loop if puzzle.edges[eid].has_knob]
    if cap_edges:
        out["pole"] = cap_edges
    return out


def edge_coupons(puzzle, eid: int, region: str, clearances, numbering=True) -> list[Coupon]:
    cfg = puzzle.cfg
    cc = cfg.calibration
    surf, topo = puzzle.surf, puzzle.topo
    ec = puzzle.edges[eid]
    xk = ec.params["xk"]
    hl = max(cc.coupon_half_length, ec.params["zone"] + ec.params["ramp"] + 0.6)
    W = cc.coupon_width
    idx = np.where((ec.u >= xk - hl) & (ec.u <= xk + hl))[0]
    i0, i1 = idx.min(), idx.max()
    Pe = ec.pts[i0:i1 + 1]
    We = ec.rulings(surf, topo.faces[ec.mover].axis)[i0:i1 + 1]
    S, E = Pe[0], Pe[-1]
    M = Pe[len(Pe) // 2]
    nM = _normals(surf, M[None])[0]
    ech = Chart(surf, surf.project(((S + E) / 2)[None])[0], nM, E - S)
    S2, E2 = ech.project(S), ech.project(E)
    nu = ech.e2  # left of the edge direction (toward the edge's left face)
    nu2 = np.array([0.0, 1.0])
    out = []
    for side, fid, sgn in (("A", ec.left, +1.0), ("B", ec.right, -1.0)):
        face = topo.faces[fid]
        # coupon sides follow surface parameter lines (orthogonal -> right-angle corners):
        # a 'lat' edge is offset in s (left face = higher s), a 'mer' edge in phi (left = lower phi)
        e = topo.edges[eid]
        sS, pS, _, _ = surf.closest(S[None])
        sE, pE, _, _ = surf.closest(E[None])
        sS, pS, sE, pE = float(sS[0]), float(pS[0]), float(sE[0]), float(pE[0])
        pE = pS + ((pE - pS + np.pi) % (2 * np.pi) - np.pi)

        def far(sv, pv):
            if e.kind == "lat":
                return sv + sgn * W, pv
            return sv, pv - sgn * W / max(surf.r(sv), 1e-6)

        def pline(s0, p0, s1, p1, n=60):
            t = np.linspace(0, 1, n)
            return surf.point(s0 + (s1 - s0) * t, p0 + (p1 - p0) * t)

        fS, fE = far(sS, pS), far(sE, pE)
        if sgn > 0:
            seq = [(Pe, We)]
            lines = [pline(sE, pE, *fE), pline(*fE, *fS), pline(*fS, sS, pS)]
        else:
            seq = [(Pe[::-1].copy(), We[::-1].copy())]
            lines = [pline(sS, pS, *fS), pline(*fS, *fE), pline(*fE, sE, pE)]
        for L3 in lines:
            seq.append((L3, _normals(surf, L3)))
        cen = surf.point(0.5 * (sS + sE + fS[0] + fE[0]) / 2, 0.5 * (pS + pE + fS[1] + fE[1]) / 2)
        cen2 = ech.project(cen)
        seq[1] = (np.vstack([seq[0][0][-1:], seq[1][0][1:]]), seq[1][1])
        seq[3] = (np.vstack([seq[3][0][:-1], seq[0][0][:1]]), seq[3][1])
        minf = min(cfg.tolerance.min_feature, 2.2)   # coupons reproduce real edges and cannot be repaired
        cen = ech.lift(cen2[None], 0.0)[0]
        chart = Chart(surf, cen, face.axis, ech.e1)
        loop = _orient(LoopInput(seq), chart, True)
        for c in clearances:
            pm = build_piece(surf, chart, [loop], cfg.shell.thickness, c, cfg.tolerance.chamfer_outer,
                             cfg.tolerance.chamfer_inner, cfg.mesh.face_max_area, minf)
            m = feat.to_manifold(pm.vertices, pm.faces)
            label = f"{region[0].upper()}{int(round(c * 100)):02d}"
            if numbering:
                polys, wh = feat.label_polygons(label + side, cc.label_height, cfg.numbering.font, False)
                ctr, scale, _ = feat.label_spot(pm.outline_inner.buffer(-cfg.tolerance.chamfer_inner), wh)
                up = np.array([0.0, 1.0]) * sgn
                up_uv = np.array([np.dot(ech.e2 * sgn, chart.e1), np.dot(ech.e2 * sgn, chart.e2)])
                m = feat.engrave_label(m, chart, label + side, ctr, up_uv, cc.label_height * max(scale, 0.6),
                                       min(cfg.numbering.depth, 0.45), cfg.shell.thickness, cfg.numbering.font, False)
            out.append(Coupon(f"{label}_{side}", region, c, feat.to_trimesh(m), face.axis.copy(), cen, ech.e1.copy(),
                              label + side, dict(edge=eid, piece=face.number)))
    return out


def _final_lock_pair(puzzle, c, chart, outer, hole) -> list[Coupon]:
    cfg = puzzle.cfg
    surf = puzzle.surf
    ff = puzzle.final_face
    T = cfg.shell.thickness
    fp = cfg.final_piece
    out = []
    lbl = f"L{int(round(c * 100)):02d}"
    # --- cap
    base_cap = puzzle._build_base(ff, c, min(cfg.tolerance.min_feature, 2.2))
    bumps, _ = puzzle._detent_positions({ff.id: base_cap}, c)
    m = feat.to_manifold(base_cap.vertices, base_cap.faces)
    bd = puzzle.boss_diameter(base_cap, ff) if fp.pull_boss else 0.0
    if bd > 0:
        m = m + feat.pull_boss(ff.center, ff.axis, bd, fp.boss_height, T)
    if bumps:
        m = m + feat.detent_spheres(bumps, fp.detent_radius)
    polys, wh = feat.label_polygons(lbl, cfg.calibration.label_height * 1.3, cfg.numbering.font, False)
    ctr, scale, _ = feat.label_spot(base_cap.outline_inner, wh)
    m = feat.engrave_label(m, base_cap.chart, lbl, ctr, np.array([0.0, 1.0]),
                           cfg.calibration.label_height * 1.3 * max(scale, 0.6), 0.4, T, cfg.numbering.font, False)
    out.append(Coupon(f"{lbl}_cap", "final_lock", c, feat.to_trimesh(m), ff.axis.copy(), ff.center, ff.hint,
                      lbl + " cap", dict(piece=ff.number)))
    # --- collar
    pm = build_piece(surf, chart, [outer, hole], T, c, cfg.tolerance.chamfer_outer, cfg.tolerance.chamfer_inner,
                     cfg.mesh.face_max_area, min(cfg.tolerance.min_feature, 2.2))
    mc = feat.to_manifold(pm.vertices, pm.faces)
    if bumps:
        mc = mc - feat.detent_spheres(bumps, fp.detent_radius, extra=0.1)
    # label on the collar band (between the hole and the outer rim), inside
    band = pm.outline_inner.buffer(-cfg.tolerance.chamfer_inner)
    polys, wh = feat.label_polygons(lbl, cfg.calibration.label_height, cfg.numbering.font, False)
    ctr, scale, _ = feat.label_spot(band, wh, margin=0.6)
    rad = ctr / max(np.linalg.norm(ctr), 1e-9)
    mc = feat.engrave_label(mc, chart, lbl, ctr, rad, cfg.calibration.label_height * max(scale, 0.5), 0.4, T,
                            cfg.numbering.font, False)
    out.append(Coupon(f"{lbl}_collar", "final_lock", c, feat.to_trimesh(mc), ff.axis.copy(), ff.center, ff.hint,
                      lbl + " collar", dict(piece="neighbours of " + str(ff.number))))

    return out


def final_lock_coupons(puzzle, clearances) -> list[Coupon]:
    """Final cap (exact copy of the real final piece) + rigid collar cut from its neighbours."""
    cfg = puzzle.cfg
    surf, topo = puzzle.surf, puzzle.topo
    ff = puzzle.final_face
    T = cfg.shell.thickness
    width = max(15.0, cfg.connector.depth * (1 + cfg.connector.size_jitter) + 9.0)
    bottom = ff.axis[2] < 0
    s_rim = ff.s_hi if bottom else ff.s_lo
    s_out = s_rim + width if bottom else s_rim - width
    phis = np.linspace(0, 2 * np.pi, 720, endpoint=False)
    ring = surf.point(np.full(len(phis), s_out), phis)
    ring = np.vstack([ring, ring[:1]])
    outer = LoopInput([(ring, _normals(surf, ring))])
    cap_loop = puzzle.loop_input(ff)
    hole = LoopInput([(P[::-1].copy(), W[::-1].copy()) for P, W in reversed(cap_loop.segments)], is_hole=True)
    chart = Chart(surf, ff.center, ff.axis, ff.hint)
    outer = _orient(outer, chart, True)
    hole = _orient(hole, chart, False)
    out = []
    fp = cfg.final_piece
    for c in clearances:
        try:
            out += _final_lock_pair(puzzle, c, chart, outer, hole)
        except MeshError as e:
            puzzle.calibration_notes = getattr(puzzle, "calibration_notes", [])
            puzzle.calibration_notes.append(f"final lock {c:.2f}: {e}")
            log.warning("final-lock coupon %.2f failed: %s", c, e)
    return out


def build_calibration(puzzle) -> list[Coupon]:
    """Calibration set.  Each region uses the best-matching real edge whose coupons can be
    built at *every* clearance (all clearances of a region come from the same edge)."""
    cc = puzzle.cfg.calibration
    cands = pick_edges(puzzle)
    out, used = [], set()
    puzzle.calibration_notes = []
    for region in cc.regions:
        if region not in cands:
            log.warning("calibration region %s not available for this shape", region)
            puzzle.calibration_notes.append(f"region {region}: not available for this shape")
            continue
        done = False
        for eid in [e for e in cands[region] if e not in used][:8]:
            try:
                cps = edge_coupons(puzzle, eid, region, cc.clearances)
            except MeshError as e:
                log.info("calibration %s: edge %d unusable (%s), trying next", region, eid, e)
                continue
            out += cps
            used.add(eid)
            done = True
            break
        if not done:
            puzzle.calibration_notes.append(f"region {region}: no edge could be turned into coupons")
            log.warning("calibration region %s: no usable edge", region)
    if cc.final_lock:
        try:
            out += final_lock_coupons(puzzle, cc.final_lock_clearances or cc.clearances)
        except MeshError as e:
            puzzle.calibration_notes.append(f"final lock: {e}")
            log.warning("final-lock coupons failed: %s", e)
    return out
