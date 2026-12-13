"""Watertight solid construction of curved puzzle pieces.

A piece is bounded by
  * an outer face on the exact outer surface,
  * an inner face on the exact inner (offset) surface,
  * side walls: ruled surfaces through the (clearance-offset) boundary curve,
    ruled along per-point directions w (see connectors / tolerances),
  * optional 45-degree chamfer bands at the outer and inner edges.

Construction per boundary loop (exterior CCW + holes CW, region on the left):
  1. take the shared edge curves and their rulings, oriented along the loop;
  2. offset each edge's wall by clearance/2 *perpendicular to the wall*
     (P + d * normalize(w x t)), slide back onto the outer surface along w;
  3. trim/join the offset edges at the corners in the piece chart;
  4. derive wall rings at chamfer depths by moving along w to offset surfaces;
  5. inset the outer/inner face boundaries by the chamfer sizes with exact 2D
     polygon offsetting (shapely), lift them back onto the surfaces;
  6. triangulate outer and inner faces (constrained Delaunay, no Steiner points
     on the boundary) in the piece chart and lift interior vertices;
  7. stitch bands between rings (1:1 quads or projection-matched zipper).
All vertices are shared, so the result is a closed 2-manifold by construction.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import shapely
import shapely.validation
import triangle as tr
from shapely.geometry import LineString, Polygon
from shapely.geometry.polygon import orient

from .surface import Chart, RevolutionSurface


@dataclass
class LoopInput:
    segments: list            # list of (pts (m,3), rulings (m,3)) oriented along the loop
    is_hole: bool = False


@dataclass
class BuiltLoop:
    P: np.ndarray             # outer wall top (on outer surface) after clearance
    W: np.ndarray             # rulings
    seg_id: np.ndarray        # source segment index per point
    w1: np.ndarray            # wall ring at depth chamfer_outer
    w2: np.ndarray            # wall ring at depth T - chamfer_inner
    i0: np.ndarray            # wall at full depth (inner surface), before inner chamfer
    ring_o: np.ndarray = None  # outer face boundary (3D)
    ring_i: np.ndarray = None  # inner face boundary (3D)
    uv_o: np.ndarray = None
    uv_i: np.ndarray = None


@dataclass
class PieceMesh:
    vertices: np.ndarray
    faces: np.ndarray
    loops: list
    chart: Chart
    outline_outer: Polygon    # chart polygon of the wall top (after clearance)
    outline_inner: Polygon    # chart polygon of the wall bottom
    info: dict = field(default_factory=dict)


class MeshError(RuntimeError):
    """Geometry construction failure; ``location`` (chart x, y) when known."""

    def __init__(self, msg, location=None):
        super().__init__(msg)
        self.location = location


# --------------------------------------------------------------------------- helpers
def _tangents(P):
    t = np.gradient(P, axis=0)
    return t / np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-12)


def _dedupe_closed(P, *others, tol=1e-4):
    keep = np.ones(len(P), bool)
    last = 0
    for i in range(1, len(P)):
        if np.linalg.norm(P[i] - P[last]) < tol:
            keep[i] = False
        else:
            last = i
    if np.linalg.norm(P[last] - P[0]) < tol and last != 0:
        keep[last] = False
    return (P[keep],) + tuple(o[keep] for o in others)


def _seg_intersection(a2, b2):
    """Intersection point of polylines a2 and b2 (closest to a2's end), or None."""
    if len(a2) < 2 or len(b2) < 2:
        return None
    inter = LineString(a2).intersection(LineString(b2))
    if inter.is_empty:
        return None
    pts = []
    for g in getattr(inter, "geoms", [inter]):
        if g.geom_type == "Point":
            pts.append((g.x, g.y))
        elif hasattr(g, "coords"):
            pts.extend(list(g.coords))
    if not pts:
        return None
    pts = np.array(pts)
    return pts[np.argmin(np.linalg.norm(pts - a2[-1], axis=1))]


def _locate(a2, p):
    """Index of segment in polyline a2 containing p (nearest segment)."""
    A, B = a2[:-1], a2[1:]
    AB = B - A
    t = np.clip(np.einsum("ij,ij->i", p - A, AB) / np.maximum(np.einsum("ij,ij->i", AB, AB), 1e-18), 0, 1)
    d = np.linalg.norm(A + t[:, None] * AB - p, axis=1)
    return int(np.argmin(d))


def _inset_ring(poly: Polygon, dist: float, which: int):
    """Exterior (which=-1) or interior #which of poly.buffer(-dist), as an (n,2) CCW/CW array."""
    if dist <= 0:
        g = poly
    else:
        g = poly.buffer(-dist, join_style="mitre", mitre_limit=2.5, quad_segs=8)
    if g.geom_type != "Polygon" or g.is_empty:
        raise MeshError(f"chamfer inset {dist} breaks the outline (feature too narrow)")
    g = orient(g, 1.0)
    return g


def _zipper(nA, nB, idxA, idxB, uvA, uvB):
    """Triangulate the band between closed loops A and B (both same orientation).

    idxA/idxB: global vertex indices. uvA/uvB: 2D coords used for matching.
    Triangles are oriented like quad (A_i, B_j, B_{j+1}, A_{i+1}).
    """
    lineB = LineString(np.vstack([uvB, uvB[:1]]))
    LB = lineB.length
    segB = np.linalg.norm(np.diff(np.vstack([uvB, uvB[:1]]), axis=0), axis=1)
    sB = np.concatenate([[0.0], np.cumsum(segB)])[:-1]
    pa = shapely.line_locate_point(lineB, shapely.points(uvA))
    # rotate B so that it starts near A[0]'s projection
    j0 = int(np.argmin(np.abs(((sB - pa[0]) + LB / 2) % LB - LB / 2)))
    order_B = np.roll(np.arange(nB), -j0)
    sB_r = (sB[order_B] - sB[j0]) % LB
    sA = (pa - sB[j0]) % LB
    if sA[0] > LB / 2:
        sA[0] -= LB
    sA = np.maximum.accumulate(np.unwrap(sA, period=LB))   # monotone along A
    tris = []
    i = j = 0
    sA_ext = np.concatenate([sA, [sA[0] + LB]])
    sB_ext = np.concatenate([sB_r, [LB]])
    while i < nA or j < nB:
        ia, ia1 = idxA[i % nA], idxA[(i + 1) % nA]
        jb, jb1 = idxB[order_B[j % nB]], idxB[order_B[(j + 1) % nB]]
        adv_a = j >= nB or (i < nA and sA_ext[i + 1] <= sB_ext[j + 1])
        if adv_a:
            tris.append((ia, jb, ia1))
            i += 1
        else:
            tris.append((ia, jb, jb1))
            j += 1
    return tris


def _quads(idxA, idxB):
    n = len(idxA)
    t = []
    for k in range(n):
        a0, a1 = idxA[k], idxA[(k + 1) % n]
        b0, b1 = idxB[k], idxB[(k + 1) % n]
        t.append((a0, b0, b1))
        t.append((a0, b1, a1))
    return t


# --------------------------------------------------------------------------- loops
def offset_level(surf: RevolutionSurface, chart: Chart, loop: LoopInput, half_gap: float, depth: float):
    """Clearance-offset boundary of one loop at one depth level.

    The nominal (shared) wall is the ruled surface P(u) + lam W(u).  Its curve on
    the offset surface at ``depth`` is offset by ``half_gap`` perpendicular to the
    wall *at that depth* (normal = W x tangent of the level curve) and slid back
    onto the level surface along W.  Doing this per level (instead of offsetting
    only the top curve) keeps the mating gap exact even where rulings twist.

    Returns (points (n,3), param (n,), rulings (n,3)); ``param`` is the position
    along the nominal loop (sample index), used to stitch levels together.
    """
    segs = []
    start = 0.0
    for k, (P, W) in enumerate(loop.segments):
        Pd = surf.lift(P, W, depth) if depth > 0 else P
        T = _tangents(Pd)
        m = np.cross(W, T)
        m /= np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-12)
        Q = surf.lift(Pd + half_gap * m, W, depth) if half_gap > 0 else Pd.copy()
        par = start + np.arange(len(P), dtype=float)
        segs.append([Q, W.copy(), chart.project(Q), par])
        start += len(P) - 1
    total = start
    n = len(segs)
    K = 28
    for k in range(n):
        A = segs[k]
        B = segs[(k + 1) % n]
        a2, b2 = A[2][-K:], B[2][:K]
        p = _seg_intersection(a2, b2)
        if p is None:
            continue
        ia = len(A[2]) - len(a2) + _locate(a2, p)
        ib = _locate(b2, p)
        P3 = chart.lift(p[None], depth)[0]
        Wc = A[1][min(ia + 1, len(A[1]) - 1)]
        pc = A[3][-1]                     # parameter of the corner itself
        A[0] = np.vstack([A[0][:ia + 1], P3[None]])
        A[1] = np.vstack([A[1][:ia + 1], Wc[None]])
        A[2] = np.vstack([A[2][:ia + 1], p[None]])
        A[3] = np.concatenate([A[3][:ia + 1], [pc]])
        B[0] = np.vstack([P3[None], B[0][ib + 1:]])
        B[1] = np.vstack([Wc[None], B[1][ib + 1:]])
        B[2] = np.vstack([p[None], B[2][ib + 1:]])
        B[3] = np.concatenate([[pc if k + 1 < n else pc - total], B[3][ib + 1:]])
    Ps, Ws, pars = [], [], []
    for Q, W, _, par in segs:
        Ps.append(Q[:-1])
        Ws.append(W[:-1])
        pars.append(par[:-1])
    P = np.vstack(Ps)
    W = np.vstack(Ws)
    W /= np.linalg.norm(W, axis=1, keepdims=True)
    par = np.concatenate(pars)
    par = np.where(par < 0, par + total, par)
    P, W, par = _dedupe_closed(P, W, par)
    return P, par, W, total


def _zipper_param(idxA, idxB, sA, sB, period):
    """Band triangulation between closed loops A and B with known monotone parameters."""
    nA, nB = len(idxA), len(idxB)
    oa = int(np.argmin(sA))
    ob = int(np.argmin(sB))
    ia_ = np.roll(np.arange(nA), -oa)
    ib_ = np.roll(np.arange(nB), -ob)
    a = np.maximum.accumulate(np.unwrap(sA[ia_], period=period))
    b = np.maximum.accumulate(np.unwrap(sB[ib_], period=period))
    base = min(a[0], b[0])
    a, b = a - base, b - base
    a_ext = np.concatenate([a, [a[0] + period]])
    b_ext = np.concatenate([b, [b[0] + period]])
    tris = []
    i = j = 0
    while i < nA or j < nB:
        A0, A1 = idxA[ia_[i % nA]], idxA[ia_[(i + 1) % nA]]
        B0, B1 = idxB[ib_[j % nB]], idxB[ib_[(j + 1) % nB]]
        if j >= nB or (i < nA and a_ext[i + 1] <= b_ext[j + 1]):
            tris.append((A0, B0, A1))
            i += 1
        else:
            tris.append((A0, B0, B1))
            j += 1
    return tris


def build_piece(surf: RevolutionSurface, chart: Chart, loops: list[LoopInput], thickness: float,
                clearance: float, ch_o: float, ch_i: float, max_area: float,
                min_feature: float | None = None) -> PieceMesh:
    T = thickness
    hg = clearance / 2.0
    # wall levels: top, outer-chamfer depth, intermediate levels (<= 0.5 mm apart so the
    # faceted wall follows the twisted ruled surface closely), inner-chamfer depth, bottom
    nmid = max(0, int(np.ceil((T - ch_i - ch_o) / 0.5)) - 1)
    mids = list(np.linspace(ch_o, T - ch_i, nmid + 2)[1:-1])
    levels = [0.0, ch_o] + mids + [T - ch_i, T]
    built: list[BuiltLoop] = []
    params = []
    for L in loops:
        res = [offset_level(surf, chart, L, hg, d) for d in levels]
        (P, pP, W, total) = res[0]
        b = BuiltLoop(P, W, None, res[1][0], res[-2][0], res[-1][0])
        b.walls = [r[0] for r in res[1:-1]]          # w1, mids..., w2
        built.append(b)
        params.append(dict(P=pP, walls=[r[1] for r in res[1:-1]], i0=res[-1][1], total=total))

    ext = [k for k, L in enumerate(loops) if not L.is_hole]
    holes = [k for k, L in enumerate(loops) if L.is_hole]
    if len(ext) != 1:
        raise MeshError("a piece needs exactly one exterior loop")
    order_idx = ext + holes
    order = [built[k] for k in order_idx]
    prm = [params[k] for k in order_idx]
    poly_o = Polygon(chart.project(order[0].P), [chart.project(h.P) for h in order[1:]])
    poly_i = Polygon(chart.project(order[0].i0), [chart.project(h.i0) for h in order[1:]])
    for nm, pg in (("outer", poly_o), ("inner", poly_i)):
        if not pg.is_valid:
            why = shapely.validation.explain_validity(pg)
            loc = None
            if "[" in why:
                try:
                    loc = tuple(float(x) for x in why.split("[")[1].rstrip("]").split()[:2])
                except ValueError:
                    pass
            raise MeshError(f"{nm} outline self-intersects: {why}", loc)
    for wr in order[0].walls:
        if not Polygon(chart.project(wr)).is_valid:
            raise MeshError("wall ring self-intersects", None)
    if min_feature:
        for nm, pg in (("outer", poly_o), ("inner", poly_i)):
            bad, loc = narrow_features(pg, min_feature)
            if bad:
                raise MeshError(f"{nm} outline has features narrower than {min_feature} mm "
                                f"(lost area {bad:.1f} mm^2)", loc)

    go = orient(poly_o, 1.0) if ch_o <= 0 else _inset_ring(poly_o, ch_o, -1)
    gi = orient(poly_i, 1.0) if ch_i <= 0 else _inset_ring(poly_i, ch_i, -1)
    if len(go.interiors) != len(holes) or len(gi.interiors) != len(holes):
        raise MeshError("chamfer inset changed the outline topology")

    def match(g, src):
        rings = [np.asarray(g.exterior.coords)[:-1]]
        ints = [np.asarray(r.coords)[:-1] for r in g.interiors]
        out = [rings[0]]
        for h in order[1:]:
            c = chart.project(getattr(h, src)).mean(axis=0)
            k = int(np.argmin([np.linalg.norm(r.mean(axis=0) - c) for r in ints]))
            out.append(ints.pop(k))
        return out

    uv_o = match(go, "P")
    uv_i = match(gi, "i0")
    for b, uo, ui in zip(order, uv_o, uv_i):
        b.uv_o = uo if ch_o > 0 else chart.project(b.P)
        b.uv_i = ui if ch_i > 0 else chart.project(b.i0)
        b.ring_o = chart.lift(b.uv_o, 0.0) if ch_o > 0 else b.P.copy()
        b.ring_i = chart.lift(b.uv_i, T) if ch_i > 0 else b.i0.copy()

    def proj_param(uv_ring, uv_src, par_src, total):
        """parameter for ring vertices: nearest point on the source polyline, interpolated."""
        line = LineString(np.vstack([uv_src, uv_src[:1]]))
        d = shapely.line_locate_point(line, shapely.points(uv_ring))
        seg = np.linalg.norm(np.diff(np.vstack([uv_src, uv_src[:1]]), axis=0), axis=1)
        cum = np.concatenate([[0.0], np.cumsum(seg)])
        par_ext = np.concatenate([par_src, [par_src[0] + total]])
        par_ext = np.maximum.accumulate(np.unwrap(par_ext, period=total))
        return np.interp(d, cum, par_ext) % total

    verts = []
    base = 0
    idx = []
    for b in order:
        d = {"walls": []}
        for name, arr in [("ring_o", b.ring_o)] + [("wall", w) for w in b.walls] + [("ring_i", b.ring_i)]:
            ids = np.arange(base, base + len(arr))
            if name == "wall":
                d["walls"].append(ids)
            else:
                d[name] = ids
            verts.append(arr)
            base += len(arr)
        idx.append(d)
    faces = []

    def tri_face(uv_loops, idx_loops, depth, flip):
        nonlocal base
        V = np.vstack(uv_loops)
        segs = []
        off = 0
        for r in uv_loops:
            n = len(r)
            segs.append(np.column_stack([np.arange(n) + off, (np.arange(n) + 1) % n + off]))
            off += n
        data = dict(vertices=V, segments=np.vstack(segs))
        if len(uv_loops) > 1:
            data["holes"] = np.array([Polygon(r).representative_point().coords[0] for r in uv_loops[1:]])
        out = tr.triangulate(data, f"pYq28a{max_area}")
        ov = out["vertices"]
        if len(ov) < len(V) or not np.allclose(ov[:len(V)], V):
            raise MeshError("triangulator moved boundary vertices")
        gmap = np.concatenate(idx_loops + [np.arange(base, base + len(ov) - len(V))])
        extra = ov[len(V):]
        if len(extra):
            verts.append(chart.lift(extra, depth))
            base += len(extra)
        t = gmap[out["triangles"]]
        if flip:
            t = t[:, ::-1]
        faces.extend(map(tuple, t))

    tri_face([b.uv_o for b in order], [d["ring_o"] for d in idx], 0.0, False)
    tri_face([b.uv_i for b in order], [d["ring_i"] for d in idx], T, True)

    for b, d, pr in zip(order, idx, prm):
        tot = pr["total"]
        s_o = proj_param(b.uv_o, chart.project(b.P), pr["P"], tot) if ch_o > 0 else pr["P"]
        s_i = proj_param(b.uv_i, chart.project(b.i0), pr["i0"], tot) if ch_i > 0 else pr["i0"]
        rings = [d["ring_o"]] + d["walls"] + [d["ring_i"]]
        pars = [s_o] + pr["walls"] + [s_i]
        for k in range(len(rings) - 1):
            faces += _zipper_param(rings[k], rings[k + 1], pars[k], pars[k + 1], tot)

    V = np.vstack(verts)
    F = np.array(faces, dtype=np.int64)
    return PieceMesh(V, F, order, chart, poly_o, poly_i)


def narrow_features(pg: Polygon, width: float):
    """Largest part of ``pg`` that disappears under a morphological opening of
    radius width/2, i.e. a feature narrower than ``width``.

    Returns (area_mm2, (x, y) location) or (0.0, None).  Corner slivers of a
    sharp polygon corner are tiny (< 1.2 mm^2) and ignored; a severed knob or a
    thin bridge between a socket and a corner is tens of mm^2.
    """
    op = pg.buffer(-width / 2, join_style="round").buffer(width / 2, join_style="round")
    diff = pg.difference(op)
    if diff.is_empty:
        return 0.0, None
    worst, loc = 0.0, None
    for g in getattr(diff, "geoms", [diff]):
        if g.area > worst:
            worst, loc = g.area, (g.centroid.x, g.centroid.y)
    return (worst, loc) if worst > 1.2 else (0.0, None)
