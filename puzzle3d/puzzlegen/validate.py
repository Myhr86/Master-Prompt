"""Automated geometry validation and mechanical assembly simulation.

Every check produces a record {name, scope, status, value, limit, detail}.
status: PASS | FAIL | WARN | INFO.  FAIL marks a hard defect: with
``validation.strict`` the puzzle is NOT exported (a report is still written).

Computationally verified here: mesh validity (watertight, manifold,
orientation, degeneracy, duplicates, self-intersections), topology, connector
pairing, inter-piece interference, gaps, coverage, dimensions, wall/feature
widths, insertion paths (swept collision test), and locking.
NOT verifiable here (physical print testing): real fit/friction, print
accuracy, layer adhesion, connector strength/fatigue, detent snap force.
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import trimesh
from manifold3d import Manifold
from scipy.spatial import cKDTree

from . import features as feat
from .mesher import narrow_features
from .tolerances import budget
from .topology import check_topology

# numpy >= 2.0 renamed trapz -> trapezoid; support both
_trapz = getattr(np, "trapezoid", None) or np.trapz


@dataclass
class Check:
    name: str
    scope: str
    status: str
    value: object = None
    limit: object = None
    detail: str = ""


@dataclass
class Report:
    checks: list = field(default_factory=list)
    meta: dict = field(default_factory=dict)

    def add(self, *a, **k):
        c = Check(*a, **k)
        self.checks.append(c)
        return c

    @property
    def failed(self):
        return [c for c in self.checks if c.status == "FAIL"]

    @property
    def ok(self):
        return not self.failed

    def counts(self):
        out = {}
        for c in self.checks:
            out[c.status] = out.get(c.status, 0) + 1
        return out

    def to_json(self, path: Path):
        def conv(o):
            if isinstance(o, (np.floating,)):
                return float(o)
            if isinstance(o, (np.integer,)):
                return int(o)
            if isinstance(o, np.ndarray):
                return o.tolist()
            return str(o)
        path.write_text(json.dumps(dict(meta=self.meta, counts=self.counts(),
                                        checks=[asdict(c) for c in self.checks]), indent=1, default=conv),
                        encoding="utf-8")

    def to_markdown(self, path: Path, title="Validation report"):
        L = [f"# {title}", ""]
        for k, v in self.meta.items():
            L.append(f"- **{k}**: {v}")
        L += ["", f"**Summary:** {self.counts()}  →  **{'PASS' if self.ok else 'FAIL'}**", ""]
        # group: global checks in full, per-piece checks aggregated
        groups: dict[str, list[Check]] = {}
        for c in self.checks:
            groups.setdefault(c.name, []).append(c)
        L += ["| Check | Scope | Status | Value | Limit | Detail |", "|---|---|---|---|---|---|"]
        for name, cs in groups.items():
            if len(cs) > 3:
                bad = [c for c in cs if c.status in ("FAIL", "WARN")]
                st = "FAIL" if any(c.status == "FAIL" for c in cs) else ("WARN" if bad else cs[0].status)
                vals = [c.value for c in cs if isinstance(c.value, (int, float, np.floating, np.integer))]
                val = f"min {min(vals):.4g} / max {max(vals):.4g}" if vals else ""
                det = "; ".join(f"{c.scope}: {c.detail or c.value}" for c in bad[:6]) or f"{len(cs)} items all {st}"
                L.append(f"| {name} | {len(cs)} items | {st} | {val} | {cs[0].limit if cs[0].limit is not None else ''} | {det} |")
            else:
                for c in cs:
                    v = f"{c.value:.4g}" if isinstance(c.value, (float, np.floating)) else (c.value if c.value is not None else "")
                    L.append(f"| {c.name} | {c.scope} | {c.status} | {v} | {c.limit if c.limit is not None else ''} | {c.detail} |")
        L += ["", "## Not computationally verifiable — requires physical print testing", "",
              "- Actual fit and friction of the connectors (printer accuracy, material shrinkage) → use the calibration set.",
              "- Strength and fatigue of knob necks; layer adhesion; repeated assembly/disassembly durability.",
              "- Detent snap force and whether the final piece is retained when the puzzle is lifted.",
              "- Elastic behaviour, creep (PLA) and humidity effects; surface quality after support removal.",
              "- Print orientation success (warping, support removal) on your specific printer.",
              "", "*Physical fit and durability are UNVERIFIED until printed and tested.*"]
        path.write_text("\n".join(L) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------- mesh checks
def _overlapping_boxes(lo: np.ndarray, hi: np.ndarray, chunk_pairs: int = 4_000_000):
    """All pairs (i < j) of overlapping axis-aligned boxes: sort-and-sweep on x, filtered on y/z.

    Pure numpy (portable; no spatial-index library), processed in chunks to bound memory.
    """
    order = np.argsort(lo[:, 0], kind="stable")
    lo_s, hi_s = lo[order], hi[order]
    n = len(order)
    ends = np.searchsorted(lo_s[:, 0], hi_s[:, 0], side="right")      # candidates k in (a, ends[a])
    cnt = np.maximum(ends - np.arange(n) - 1, 0)
    out_i, out_j = [], []
    a0 = 0
    while a0 < n:
        csum = np.cumsum(cnt[a0:])
        a1 = a0 + max(1, int(np.searchsorted(csum, chunk_pairs, side="right")))
        c = cnt[a0:a1]
        if c.sum():
            a = np.repeat(np.arange(a0, a1), c)
            first = np.repeat(np.cumsum(c) - c, c)
            b = a + 1 + (np.arange(len(a)) - first)
            ok = ((lo_s[a, 1] <= hi_s[b, 1]) & (lo_s[b, 1] <= hi_s[a, 1]) &
                  (lo_s[a, 2] <= hi_s[b, 2]) & (lo_s[b, 2] <= hi_s[a, 2]))
            ia, ib = order[a[ok]], order[b[ok]]
            out_i.append(np.minimum(ia, ib))
            out_j.append(np.maximum(ia, ib))
        a0 = a1
    if not out_i:
        return np.zeros(0, np.int64), np.zeros(0, np.int64)
    return np.concatenate(out_i).astype(np.int64), np.concatenate(out_j).astype(np.int64)


def self_intersections(V: np.ndarray, F: np.ndarray, eps=1e-9, max_report=5):
    """Count pairs of non-adjacent triangles that intersect (edge-through-triangle test).

    Broad phase: sort-and-sweep over triangle bounding boxes.
    Narrow phase: vectorised Moller-Trumbore of the 6 edges against the other triangle.
    Touching only at shared vertices/edges is excluded by construction.
    """
    T = V[F]
    lo, hi = T.min(1) - 1e-7, T.max(1) + 1e-7
    i, j = _overlapping_boxes(lo, hi)
    share = (F[i][:, :, None] == F[j][:, None, :]).any(axis=(1, 2))
    i, j = i[~share], j[~share]
    if len(i) == 0:
        return 0, []

    def seg_tri(P0, P1, A, B, Cc):
        e1, e2 = B - A, Cc - A
        D = P1 - P0
        h = np.cross(D, e2)
        a = np.einsum("ij,ij->i", e1, h)
        ok = np.abs(a) > 1e-14
        f = np.where(ok, 1.0 / np.where(ok, a, 1), 0)
        s = P0 - A
        u = f * np.einsum("ij,ij->i", s, h)
        q = np.cross(s, e1)
        v = f * np.einsum("ij,ij->i", D, q)
        t = f * np.einsum("ij,ij->i", e2, q)
        return ok & (u > eps) & (v > eps) & (u + v < 1 - eps) & (t > eps) & (t < 1 - eps)

    hit = np.zeros(len(i), bool)
    Ti, Tj = T[i], T[j]
    for a, b in ((0, 1), (1, 2), (2, 0)):
        hit |= seg_tri(Ti[:, a], Ti[:, b], Tj[:, 0], Tj[:, 1], Tj[:, 2])
        hit |= seg_tri(Tj[:, a], Tj[:, b], Ti[:, 0], Ti[:, 1], Ti[:, 2])
    idx = np.where(hit)[0]
    return int(len(idx)), [(int(i[k]), int(j[k])) for k in idx[:max_report]]


def mesh_checks(rep: Report, name: str, m: trimesh.Trimesh, expect_genus=0, self_int=True):
    V, F = np.asarray(m.vertices), np.asarray(m.faces)
    raw = trimesh.Trimesh(V, F, process=False)
    merged = trimesh.Trimesh(V, F, process=True)       # what a slicer sees after STL import
    ok = raw.is_watertight and merged.is_watertight
    rep.add("watertight", name, "PASS" if ok else "FAIL", ok)
    rep.add("winding consistent", name, "PASS" if raw.is_winding_consistent else "FAIL")
    vol = raw.volume
    rep.add("outward orientation (volume > 0)", name, "PASS" if vol > 0 else "FAIL", float(vol))
    comps = len(raw.split(only_watertight=False))
    rep.add("single connected body", name, "PASS" if comps == 1 else "FAIL", comps, 1)
    genus = (2 - raw.euler_number) // 2
    rep.add("genus (topological holes)", name, "PASS" if genus == expect_genus else "FAIL", int(genus), expect_genus)
    areas = raw.area_faces
    nd = int((areas < 1e-9).sum())
    rep.add("degenerate triangles", name, "PASS" if nd == 0 else "FAIL", nd, 0)
    edges = raw.edges_unique_length
    rep.add("shortest edge [mm]", name, "PASS" if edges.min() > 1e-5 else "FAIL", float(edges.min()), ">1e-5")
    dupv = len(cKDTree(V).query_pairs(1e-7))
    rep.add("duplicate vertices", name, "PASS" if dupv == 0 else "FAIL", dupv, 0)
    fs = np.sort(F, axis=1)
    dupf = len(fs) - len(np.unique(fs, axis=0))
    rep.add("duplicate faces", name, "PASS" if dupf == 0 else "FAIL", dupf, 0)
    try:
        feat.to_manifold(V, F)
        rep.add("manifold kernel accepts mesh", name, "PASS")
    except Exception as e:  # noqa: BLE001
        rep.add("manifold kernel accepts mesh", name, "FAIL", detail=str(e))
    if self_int:
        n, ex = self_intersections(V, F)
        rep.add("self-intersections", name, "PASS" if n == 0 else "FAIL", n, 0, f"examples {ex}" if n else "")


# --------------------------------------------------------------------------- puzzle validation
def _man(m: trimesh.Trimesh) -> Manifold:
    return feat.to_manifold(m.vertices, m.faces)


def _ivol(a: Manifold, b: Manifold) -> float:
    return float((a ^ b).volume())


def validate_puzzle(puzzle, rep: Report | None = None, log=print) -> Report:
    cfg = puzzle.cfg
    vc = cfg.validation
    rep = rep or Report()
    topo, surf = puzzle.topo, puzzle.surf
    T = cfg.shell.thickness
    c = cfg.tolerance.clearance
    t0 = time.time()
    rep.meta.update(name=cfg.name, shape=cfg.shape.type, pieces=len(topo.faces), clearance=c,
                    seed=cfg.seed, layout=topo.summary(), repairs=len(puzzle.repairs))

    # ---- topology
    try:
        for d in check_topology(topo):
            rep.add("topology", "global", "PASS", detail=d)
    except AssertionError as e:
        rep.add("topology", "global", "FAIL", detail=str(e))

    # ---- connectors
    for e in topo.edges:
        ec = puzzle.edges[e.id]
        users = [f.id for f in topo.faces if any(eid == e.id for eid, _ in f.loop)]
        okp = sorted(users) == sorted([e.left, e.right])
        if ec.has_knob:
            okp &= {ec.male_face, ec.female_face} == {e.left, e.right}
        rep.add("connector pairing (shared curve, one male + one female)", f"edge {e.id}",
                "PASS" if okp else "FAIL", detail="" if okp else f"used by {users}")
    nk = sum(ec.has_knob for ec in puzzle.edges.values())
    rep.add("edges with knobs", "global", "INFO", nk, detail=f"{nk} of {len(topo.edges)} edges carry a connector "
            f"(edges < {cfg.connector.min_edge_length} mm stay plain)")
    for f in topo.faces:
        ks = [eid for eid, _ in f.loop if puzzle.edges[eid].has_knob]
        rep.add("piece has interlocking connectors", f"#{f.number}", "PASS" if len(ks) >= 2 else
                ("WARN" if len(ks) == 1 else "FAIL"), len(ks), ">=2")
    min_neck = min(ec.params["wn"] for ec in puzzle.edges.values() if ec.has_knob)
    bud = budget(cfg, min_neck)
    rep.add("min connector neck at visible face [mm]", "global",
            "PASS" if bud.neck_min_outer_face >= cfg.tolerance.min_feature else "FAIL",
            bud.neck_min_outer_face, cfg.tolerance.min_feature)
    rep.add("min connector neck on wall [mm]", "global",
            "PASS" if bud.neck_min_wall >= cfg.tolerance.min_feature else "FAIL", bud.neck_min_wall,
            cfg.tolerance.min_feature)
    rep.add("knob undercut per side [mm]", "global", "PASS" if bud.undercut_per_side >= 0.8 else "WARN",
            bud.undercut_per_side, ">=0.8")
    rep.add("shell thickness under numbers [mm]", "global",
            "PASS" if bud.min_shell_at_label >= 3 * cfg.nozzle_diameter else "FAIL",
            bud.min_shell_at_label, 3 * cfg.nozzle_diameter)
    if cfg.final_piece.detents:
        rep.add("final-piece detent interference [mm]", "global", "INFO", bud.detent_interference,
                detail="elastic snap; requires print testing")

    # ---- per piece mesh + features
    for f in topo.by_order:
        p = puzzle.pieces[f.id]
        nm = f"#{f.number}"
        mesh_checks(rep, nm, p.mesh, self_int=vc.self_intersection)
        for which, pg in (("outer", p.base.outline_outer), ("inner", p.base.outline_inner)):
            area, loc = narrow_features(pg, cfg.tolerance.min_feature)
            rep.add(f"min feature width ({which} face)", nm, "PASS" if area == 0 else "FAIL",
                    0.0 if area == 0 else area, f">= {cfg.tolerance.min_feature} mm",
                    "" if area == 0 else f"narrow region {area:.1f} mm^2 at {loc}")
        # shell thickness sampled along the piece axis direction from outer face vertices
        V = np.asarray(p.mesh.vertices)
        sd = surf.signed_distance(V)
        outer = V[np.abs(sd) < 1e-6]
        # only points well inside the outline (rays near the edge exit through the wall/chamfer)
        from shapely import points as _pts
        uvo = p.base.chart.project(outer)
        inner_core = p.base.outline_inner.buffer(-1.0).intersection(p.base.outline_outer.buffer(-1.0))
        outer = outer[inner_core.contains(_pts(uvo))] if not inner_core.is_empty else outer[:0]
        rng = np.random.default_rng(f.id)
        samp = outer[rng.choice(len(outer), min(60, len(outer)), replace=False)]
        _, _, _, n = surf.closest(samp)
        locs, ray_idx, _ = p.mesh.ray.intersects_location(samp - n * 1e-4, -n, multiple_hits=True)
        thick = []
        for k in range(len(samp)):
            h = locs[ray_idx == k]
            if len(h):
                dd = np.linalg.norm(h - samp[k], axis=1)
                dd = dd[dd > 1e-3]
                if len(dd):
                    thick.append(dd.min())
        if thick:
            tmin = float(np.min(thick))
            lim = T - cfg.numbering.depth - 0.05
            rep.add("sampled wall thickness [mm]", nm, "PASS" if tmin >= lim else "FAIL", tmin, f">= {lim:.2f}")
        rep.add("label size (fraction of nominal text height)", nm, "PASS" if p.label_scale >= 0.7 else "WARN",
                round(p.label_scale, 2), ">= 0.7")

    # ---- assembly: interference, gaps
    mans = {f.id: _man(puzzle.pieces[f.id].mesh) for f in topo.faces}
    pairs = sorted({tuple(sorted((e.left, e.right))) for e in topo.edges})
    for a, b in pairs:
        iv = _ivol(mans[a], mans[b])
        na, nb = topo.faces[a].number, topo.faces[b].number
        rep.add("no interference between assembled neighbours [mm^3]", f"#{na}-#{nb}",
                "PASS" if iv < 1e-3 else "FAIL", iv, "<1e-3")
        ff = puzzle.final_face.id
        if cfg.final_piece.detents and ff in (a, b):
            # the detent bump rests in its dimple with 0.1 mm clearance: measure the rigid walls
            ma = feat.to_manifold(puzzle.base[a].vertices, puzzle.base[a].faces) if a == ff else mans[a]
            mb = feat.to_manifold(puzzle.base[b].vertices, puzzle.base[b].faces) if b == ff else mans[b]
            gd = float(mans[a].min_gap(mans[b], 2.0))
            rep.add("detent bump-to-dimple clearance [mm]", f"#{na}-#{nb}", "PASS" if gd > 0.05 else "FAIL", gd, ">0.05")
        else:
            ma, mb = mans[a], mans[b]
        g = float(ma.min_gap(mb, 2.0))
        rep.add("min gap between neighbours [mm]", f"#{na}-#{nb}",
                "PASS" if g >= 0.7 * c - 1e-3 else ("FAIL" if g <= 1e-4 else "WARN"), g, f">= {0.7 * c:.3f}")
    # non-adjacent overlap (e.g. corners): any two pieces whose bboxes overlap
    bbs = {fid: puzzle.pieces[fid].mesh.bounds for fid in mans}
    adj = set(pairs)
    nn = 0
    for a in mans:
        for b in mans:
            if a < b and (a, b) not in adj:
                A, B = bbs[a], bbs[b]
                if np.all(A[0] <= B[1]) and np.all(B[0] <= A[1]):
                    iv = _ivol(mans[a], mans[b])
                    nn += 1
                    if iv >= 1e-3:
                        rep.add("no interference between non-adjacent pieces", f"#{topo.faces[a].number}-#{topo.faces[b].number}", "FAIL", iv)
    rep.add("no interference between non-adjacent pieces", f"{nn} bbox-overlapping pairs", "PASS")

    # max gap: wall mid-depth samples vs the nearest other piece
    gaps = []
    for f in topo.faces:
        L = puzzle.base[f.id].loops[0]
        mid = surf.lift(L.P, L.W, T / 2)
        rng = np.random.default_rng(1000 + f.id)
        sel = rng.choice(len(mid), min(vc.gap_samples // 4, len(mid)), replace=False)
        pts = mid[sel]
        best = np.full(len(pts), np.inf)
        for nb in topo.neighbors(f.id):
            _, dist, _ = trimesh.proximity.closest_point(puzzle.pieces[nb].mesh, pts)
            best = np.minimum(best, dist)
        gaps.append(best)
    gaps = np.concatenate(gaps)
    p99, gmax = float(np.percentile(gaps, 99)), float(gaps.max())
    rep.add("wall gap 99th percentile [mm]", "global", "PASS" if p99 <= 1.5 * c + 0.03 else "WARN", p99,
            f"<= {1.5 * c + 0.03:.3f}")
    rep.add("wall gap maximum [mm] (visible seam)", "global", "PASS" if gmax <= 2.5 * c + 0.1 else "FAIL", gmax,
            f"<= {2.5 * c + 0.1:.3f}", "largest gaps occur at piece corners (corner trimming)")
    rep.add("wall gap median [mm]", "global", "INFO", float(np.median(gaps)), c)

    # coverage & dimensions
    ideal = surf.total_area * T  # first-order shell volume; refined below
    s, phi = np.meshgrid(np.linspace(0, surf.length, 4001), [0.0])
    # exact shell volume via Pappus on the profile ring: V = int 2 pi rho_mid * T * ds (first order + curvature)
    from .surface import RevolutionSurface  # noqa
    rho_o = surf.rho
    rho_i = surf.rho - T * surf.nr
    z_i = surf.z - T * surf.nz

    def solid_vol(r, z):
        return abs(_trapz(np.pi * r ** 2 * np.gradient(z)))
    ideal = solid_vol(rho_o, surf.z) - solid_vol(np.maximum(rho_i, 0), z_i)
    total = sum(float(puzzle.pieces[f.id].mesh.volume) for f in topo.faces)
    boss = 0.0
    if cfg.final_piece.pull_boss:
        bd = getattr(puzzle, "boss_dia", cfg.final_piece.boss_diameter)
        boss = np.pi * (bd / 2) ** 2 * cfg.final_piece.boss_height
        rep.add("final-piece pull boss diameter [mm]", "global",
                "INFO" if bd >= cfg.final_piece.boss_diameter - 1e-6 else "WARN", bd, cfg.final_piece.boss_diameter,
                "" if bd >= cfg.final_piece.boss_diameter - 1e-6 else
                ("reduced to fit the final piece" if bd > 0 else "omitted: final piece too small"))
    cov = (total - boss) / ideal
    rep.add("material coverage of ideal shell", "global", "PASS" if 0.93 <= cov <= 1.0 else "FAIL", cov,
            "0.93..1.0", "volume lost to clearance gaps, chamfers and engraved numbers")
    allv = np.vstack([puzzle.pieces[f.id].base.vertices for f in topo.faces])
    ext = allv.max(0) - allv.min(0)
    D, H = cfg.shape.diameter, cfg.shape.height if cfg.shape.type != "sphere" else cfg.shape.diameter
    errD = max(abs(ext[0] - D), abs(ext[1] - D))
    errH = abs(ext[2] - H)
    rep.add("assembled outside diameter [mm]", "global", "PASS" if errD < 0.05 else "FAIL", float(max(ext[:2])), D)
    rep.add("assembled height [mm]", "global", "PASS" if errH < 0.05 else "FAIL", float(ext[2]), H)
    # exterior fidelity: outer face vertices lie on the exact surface
    dev = max(float(np.abs(surf.signed_distance(puzzle.pieces[f.id].base.vertices)).min()) for f in topo.faces)
    rep.add("outer faces on exact surface (max |sd| of closest vertex)", "global", "PASS" if dev < 1e-5 else "FAIL", dev)
    log(f"  static checks done in {time.time() - t0:.1f}s")

    # ---- mechanical simulation
    if vc.insertion_sweep:
        t1 = time.time()
        insertion_sweep(puzzle, rep, mans)
        log(f"  insertion sweep done in {time.time() - t1:.1f}s")
    if vc.locking:
        t1 = time.time()
        locking_analysis(puzzle, rep, mans)
        log(f"  locking analysis done in {time.time() - t1:.1f}s")
    rep.meta["validation_seconds"] = round(time.time() - t0, 1)
    return rep


SWEEP_STEPS = [0.02, 0.08, 0.2, 0.4, 0.7, 1.0, 1.5, 2.2, 3.0, 4.5, 6.5, 9.0, 13.0, 20.0]


def insertion_sweep(puzzle, rep: Report, mans: dict):
    """Reverse-path test: for every piece k (in assembly order), translate it outward along its
    insertion axis through the full insertion stroke and verify it never collides with any piece
    placed before it.  A collision-free removal path is a collision-free insertion path."""
    topo = puzzle.topo
    ff = puzzle.final_face
    base_final = None
    if puzzle.cfg.final_piece.detents:
        # detent bumps interfere by design (elastic snap); test the rigid geometry without them
        base_final = feat.to_manifold(puzzle.base[ff.id].vertices, puzzle.base[ff.id].faces)
    placed = []
    worst_all = 0.0
    for f in topo.by_order:
        m = base_final if (f.id == ff.id and base_final is not None) else mans[f.id]
        b0 = puzzle.pieces[f.id].mesh.bounds
        b1 = b0 + f.axis * SWEEP_STEPS[-1]
        lo, hi = np.minimum(b0[0], b1[0]) - 0.5, np.maximum(b0[1], b1[1]) + 0.5
        others = [o for o in placed
                  if np.all(puzzle.pieces[o].mesh.bounds[0] <= hi) and np.all(lo <= puzzle.pieces[o].mesh.bounds[1])]
        worst = 0.0
        hit_at = None
        for t in SWEEP_STEPS:
            mt = m.translate(tuple(f.axis * t))
            bt = puzzle.pieces[f.id].mesh.bounds + f.axis * t
            for o in others:
                ob = puzzle.pieces[o].mesh.bounds
                if np.any(ob[0] > bt[1] + 0.01) or np.any(bt[0] > ob[1] + 0.01):
                    continue
                iv = _ivol(mt, mans[o])
                if iv > worst:
                    worst = iv
                    hit_at = (t, topo.faces[o].number)
        worst_all = max(worst_all, worst)
        rep.add("insertion path collision-free [mm^3]", f"#{f.number}", "PASS" if worst < 1e-3 else "FAIL",
                worst, "<1e-3", "" if worst < 1e-3 else f"collides at {hit_at[0]} mm with #{hit_at[1]}")
        placed.append(f.id)
    return worst_all


def locking_analysis(puzzle, rep: Report, mans: dict):
    """With the puzzle fully assembled, try to move each piece by small rigid translations.

    * outward along its axis, sampled along a full pull-out stroke (0.3 .. 2.4 mm): must be BLOCKED for every piece except the final one
      (whose outward path is free by design — it is retained by friction/detents);
    * inward along its axis 0.6 mm: must be BLOCKED for every piece (tapered seat);
    * tangential 1.5 mm in 4 directions: must be BLOCKED (knob interlock).
    """
    topo = puzzle.topo
    ff = puzzle.final_face
    for f in topo.faces:
        m = mans[f.id]
        nbrs = list(topo.neighbors(f.id))
        if f.id == ff.id and puzzle.cfg.final_piece.detents:
            m = feat.to_manifold(puzzle.base[f.id].vertices, puzzle.base[f.id].faces)

        def blocked(vec):
            mt = m.translate(tuple(vec))
            return max(_ivol(mt, mans[o]) for o in nbrs)

        out = max(blocked(f.axis * t) for t in np.arange(0.2, 2.61, 0.2))
        inn = blocked(-f.axis * 0.6)
        ch = puzzle.chart(f)
        tang = min(blocked(d * 1.5) for d in (ch.e1, -ch.e1, ch.e2, -ch.e2))
        nm = f"#{f.number}"
        if f.id == ff.id:
            rep.add("final piece removable outward (rigid geometry)", nm, "PASS" if out < 1e-3 else "FAIL", out,
                    "<1e-3")
        else:
            # rigid removal along the only free direction is impossible if ANY interference occurs
            rep.add("locked against outward pull-out [mm^3 overlap]", nm, "PASS" if out > 1e-3 else "FAIL", out,
                    ">1e-3")
            # lock engagement depth: undercut that must be elastically overcome to pull the piece out
            t_eff = puzzle.cfg.shell.thickness - puzzle.cfg.tolerance.chamfer_outer - puzzle.cfg.tolerance.chamfer_inner
            eng = 0.0
            for o in nbrs:
                g = topo.faces[o]
                if g.order > f.order and any(puzzle.edges[e].has_knob for e in topo.edges_between(f.id, o)):
                    th = np.arccos(np.clip(f.axis @ g.axis, -1, 1))
                    eng = max(eng, t_eff * np.tan(min(th, np.radians(60))) - puzzle.cfg.tolerance.clearance)
            cls = "strong" if eng >= 0.4 else ("light" if eng >= 0.1 else "friction only")
            rep.add("lock engagement depth [mm]", nm, "PASS" if eng >= 0.1 else "WARN", float(eng), ">=0.1",
                    cls)
        rep.add("seated: cannot be pushed inward [mm^3 overlap]", nm, "PASS" if inn > 0.02 else "WARN", inn, ">0.02")
        rep.add("locked tangentially [mm^3 overlap, weakest dir]", nm, "PASS" if tang > 0.05 else "FAIL", tang,
                ">0.05")


# --------------------------------------------------------------------------- stand & calibration
def validate_stand(puzzle, stand, rep: Report, log=print) -> Report:
    mesh_checks(rep, "stand", stand.mesh_print)
    sm = _man(stand.mesh_assembled)
    worst, gap = 0.0, 1e9
    for fid, p in puzzle.pieces.items():
        if p.mesh.bounds[0][2] > stand.mesh_assembled.bounds[1][2] + 1:
            continue
        pm = _man(p.mesh)
        worst = max(worst, _ivol(sm, pm))
        gap = min(gap, sm.min_gap(pm, 5.0))
    rep.add("stand ↔ puzzle interference [mm³]", "stand", "PASS" if worst < 1e-3 else "FAIL", worst, "<1e-3")
    rep.add("stand ↔ puzzle min gap [mm]", "stand", "PASS" if gap > 0.1 else "WARN", gap, ">0.1",
            "puzzle rests on the cradle rim/bottom" if gap <= 0.1 else "")
    for k, v in stand.info.items():
        rep.add(f"stand {k}", "stand", "INFO", v if isinstance(v, (int, float)) else str(v))
    return rep


def validate_calibration(puzzle, coupons, rep: Report, log=print) -> Report:
    """Mesh checks for every coupon plus mating-pair clearance checks."""
    for note in getattr(puzzle, "calibration_notes", []):
        rep.add("calibration coverage", "calibration", "WARN", detail=note)
    regions = sorted({cp.region for cp in coupons})
    rep.add("calibration regions generated", "calibration", "PASS" if coupons else "FAIL", ", ".join(regions))
    by = {}
    for cp in coupons:
        mesh_checks(rep, cp.name, cp.mesh, expect_genus=1 if cp.name.endswith("collar") else 0)
        by[cp.name] = cp
    for name, a in by.items():
        if name.endswith("_A"):
            b = by.get(name[:-1] + "B")
        elif name.endswith("_cap"):
            b = by.get(name[:-3] + "collar")
        else:
            continue
        if b is None:
            rep.add("calibration pair present", name, "FAIL", detail="mate missing")
            continue
        ma, mb = _man(a.mesh), _man(b.mesh)
        iv = _ivol(ma, mb)
        g = ma.min_gap(mb, 2.0)
        c = a.clearance
        rep.add("calibration pair interference [mm³]", name, "PASS" if iv < 1e-3 else "FAIL", iv, "<1e-3")
        if name.endswith("_cap"):     # detent bump sits in its dimple → small gap by design
            rep.add("calibration pair min gap [mm]", name, "PASS" if g > 0.05 else "FAIL", g, ">0.05",
                    "detent bump ↔ dimple")
        else:
            ok = 0.7 * c <= g <= c + 0.05
            rep.add("calibration pair min gap [mm]", name, "PASS" if ok else "FAIL", g,
                    f"[{0.7 * c:.3f}, {c + 0.05:.3f}]")
    return rep
