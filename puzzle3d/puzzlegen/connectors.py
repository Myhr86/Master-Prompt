"""Jigsaw connector (knob) generation on shared edges.

Each topological edge gets exactly ONE curve, generated in a local
tangent-plane chart at the edge midpoint (near-isometric, so millimetres in
the design are millimetres on the surface) and lifted onto the exact outer
surface.  Both neighbouring pieces use this same curve, so male and female
connectors are complementary by construction; clearance is applied later,
per piece, as an offset of half the total gap.

Knob construction (2D, edge coordinates u along / v across the edge):
    union(baseline half-plane, neck strip, head ellipse)
      -> morphological closing with head_fillet (head/neck junction)
      -> closing with neck_fillet (neck/baseline junction)
This yields a G1, self-intersection-free outline with guaranteed minimum
concave radii (no sharp stress raisers).  The knob is placed in a rigid
local frame (no fan distortion on strongly curved latitude edges) blended
smoothly into the true base path.

Each sample also carries ``b`` in [0, 1]: the wall-ruling blend factor.
b = 1 in the knob zone (walls parallel to the insertion axis of the piece
inserted later), b = 0 near the corners (walls along the surface normal).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from .config import ConnectorConfig
from .surface import Chart, RevolutionSurface
from .topology import Edge, Topology


@dataclass
class EdgeCurve:
    edge_id: int
    pts: np.ndarray           # (M,3) on the outer surface, from v0 to v1
    b: np.ndarray             # (M,) ruling blend factor
    u: np.ndarray             # (M,) along-edge coordinate (mm, chart)
    v: np.ndarray             # (M,) across coordinate (+ = toward left face)
    length: float
    has_knob: bool
    sign: int                 # +1: knob protrudes into the left face, -1: into the right face
    tip_index: int            # sample index of the knob tip (-1 if none)
    mover: int                # face inserted later (walls in the knob zone follow its axis)
    left: int
    right: int
    params: dict = field(default_factory=dict)

    @property
    def male_face(self) -> int:
        return self.right if self.sign > 0 else self.left

    @property
    def female_face(self) -> int:
        return self.left if self.sign > 0 else self.right

    def rulings(self, surf: RevolutionSurface, mover_axis: np.ndarray) -> np.ndarray:
        _, _, _, n = surf.closest(self.pts)
        w = (1.0 - self.b)[:, None] * n + self.b[:, None] * np.asarray(mover_axis)[None, :]
        return w / np.linalg.norm(w, axis=1, keepdims=True)


def _smoothstep(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def _resample(poly: np.ndarray, spacing: float) -> np.ndarray:
    seg = np.linalg.norm(np.diff(poly, axis=0), axis=1)
    keep = np.concatenate([[True], seg > 1e-9])
    poly = poly[keep]
    seg = np.linalg.norm(np.diff(poly, axis=0), axis=1)
    s = np.concatenate([[0.0], np.cumsum(seg)])
    n = max(2, int(math.ceil(s[-1] / spacing)) + 1)
    t = np.linspace(0, s[-1], n)
    return np.column_stack([np.interp(t, s, poly[:, 0]), np.interp(t, s, poly[:, 1])])


def base_path(surf: RevolutionSurface, e: Edge, n: int = 600) -> np.ndarray:
    if e.kind == "lat":
        phi = np.linspace(e.phi0, e.phi1, n)
        return surf.point(np.full(n, e.s0), phi)
    s = np.linspace(e.s0, e.s1, n)
    return surf.point(s, np.full(n, e.phi0))


def knob_outline(Le: float, xk: float, wn: float, rh: float, depth: float, curv: float,
                 skew: float, nf: float, hf: float) -> np.ndarray:
    """Top chain (u, v) from (0,0) to (Le,0) of a male knob protruding to +v."""
    ax = np.array([math.sin(skew), math.cos(skew)])
    perp = np.array([ax[1], -ax[0]])
    hc = depth - rh * curv
    C = np.array([xk, 0.0]) + hc * ax
    head = affinity.scale(Point(0, 0).buffer(rh, quad_segs=48), 1.0, curv, origin=(0, 0))
    head = affinity.rotate(head, -math.degrees(skew), origin=(0, 0))
    head = affinity.translate(head, C[0], C[1])
    P0 = np.array([xk, -1.0])
    neck = Polygon([P0 - perp * wn / 2, P0 + perp * wn / 2, C + perp * wn / 2, C - perp * wn / 2])
    knob = unary_union([head, neck]).buffer(hf, quad_segs=24).buffer(-hf, quad_segs=24)
    U = unary_union([box(-8, -15, Le + 8, 0), knob]).buffer(nf, quad_segs=24).buffer(-nf, quad_segs=24)
    U = U.intersection(box(0, -15, Le, depth + 10))
    if U.geom_type != "Polygon":
        raise ValueError("knob outline is not a single polygon")
    ring = np.asarray(orient(U, 1.0).exterior.coords)[:-1]
    i_end = int(np.argmin(np.hypot(ring[:, 0] - Le, ring[:, 1])))
    i_start = int(np.argmin(np.hypot(ring[:, 0], ring[:, 1])))
    # CCW: ... (Le,0) -> top chain -> (0,0) ...
    if i_start >= i_end:
        chain = ring[i_end:i_start + 1]
    else:
        chain = np.concatenate([ring[i_end:], ring[:i_start + 1]])
    chain = chain[::-1].copy()
    chain[0] = (0.0, 0.0)
    chain[-1] = (Le, 0.0)
    return chain


def generate_edge(surf: RevolutionSurface, topo: Topology, e: Edge, cfg: ConnectorConfig,
                  spacing: float, seed: int, sign: int, attempt: int = 0) -> EdgeCurve:
    rng = np.random.default_rng([seed, e.id, attempt, 7919])
    base3 = base_path(surf, e)
    seg = np.linalg.norm(np.diff(base3, axis=0), axis=1)
    s3 = np.concatenate([[0.0], np.cumsum(seg)])
    imid = int(np.searchsorted(s3, s3[-1] / 2))
    M = base3[imid]
    _, _, _, nM = surf.closest(M[None])
    chart = Chart(surf, M, nM[0], base3[-1] - base3[0])
    base2 = chart.project(base3)
    d2 = np.linalg.norm(np.diff(base2, axis=0), axis=1)
    ub = np.concatenate([[0.0], np.cumsum(d2)])
    Le = float(ub[-1])
    tang = np.gradient(base2, ub, axis=0)
    tang /= np.linalg.norm(tang, axis=1, keepdims=True)

    def base_at(u):
        return np.column_stack([np.interp(u, ub, base2[:, 0]), np.interp(u, ub, base2[:, 1])])

    def tang_at(u):
        t = np.column_stack([np.interp(u, ub, tang[:, 0]), np.interp(u, ub, tang[:, 1])])
        return t / np.linalg.norm(t, axis=1, keepdims=True)

    scale = max(0.7, 1.0 - 0.06 * attempt)
    has_knob = Le >= cfg.min_edge_length
    j = lambda a: rng.uniform(-a, a)
    params: dict = {}
    if has_knob:
        rh = 0.5 * cfg.head_diameter * scale * (1 + j(cfg.size_jitter))
        wn = cfg.neck_width * max(scale, 0.92) * (1 + j(cfg.size_jitter))
        depth = cfg.depth * scale * (1 + 0.5 * j(cfg.size_jitter))
        skew = math.radians(j(cfg.skew_jitter_deg))
        zone = rh + abs((depth - rh) * math.sin(skew)) + cfg.knob_zone_margin
        # the ruling ramp must finish >= END_MARGIN before the corners (walls there follow the normal)
        END_MARGIN = 1.5
        ramp = min(cfg.ruling_ramp, max(2.0, Le / 2 - zone - END_MARGIN))
        lim = max(zone + ramp + END_MARGIN, rh + cfg.neck_fillet + 2.0)
        xk = Le / 2 + j(cfg.position_jitter) * Le
        xk = float(np.clip(xk, min(lim, Le / 2), max(Le - lim, Le / 2)))
        chain = knob_outline(Le, xk, wn, rh, depth, cfg.curvature, skew, cfg.neck_fillet, cfg.head_fillet)
        params = dict(rh=rh, wn=wn, depth=depth, skew=skew, xk=xk, zone=zone, ramp=ramp)
    else:
        chain = np.array([[0.0, 0.0], [Le, 0.0]])
        xk, zone = Le / 2, 0.0
    uv = _resample(chain, spacing)
    u, v = uv[:, 0], uv[:, 1]

    # baseline wobble (zero at the ends and in the knob zone)
    if cfg.wobble > 0:
        c = rng.normal(size=3)
        w = (c[0] * np.sin(np.pi * u / Le) + c[1] * np.sin(2 * np.pi * u / Le)
             + c[2] * np.sin(3 * np.pi * u / Le))
        w *= cfg.wobble / max(1e-9, np.abs(w).max()) * rng.uniform(0.5, 1.0)
        if has_knob:
            w *= 1.0 - _smoothstep(1.0 - (np.abs(u - xk) - zone) / 3.0)
        v = v + w
    v = sign * v

    # map edge coordinates into the chart: rigid knob frame blended into the base path
    P_curve = base_at(u) + v[:, None] * (tang_at(u) @ np.array([[0, 1], [-1, 0]]))
    if has_knob:
        tk = tang_at(np.array([xk]))[0]
        nk = np.array([-tk[1], tk[0]])
        Bk = base_at(np.array([xk]))[0]
        P_rigid = Bk + (u - xk)[:, None] * tk + v[:, None] * nk
        beta = _smoothstep(1.0 - (np.abs(u - xk) - zone) / 4.0)[:, None]
        P2 = (1 - beta) * P_curve + beta * P_rigid
        bfac = _smoothstep(1.0 - (np.abs(u - xk) - zone) / max(params["ramp"], 1e-6))
        tip = int(np.argmax(np.abs(v)))
    else:
        P2 = P_curve
        bfac = np.zeros(len(u))
        tip = -1
    pts = chart.lift(P2, 0.0)
    pts[0] = base3[0]
    pts[-1] = base3[-1]
    mover = e.left if topo.faces[e.left].order > topo.faces[e.right].order else e.right
    return EdgeCurve(e.id, pts, bfac, u, v, Le, has_knob, sign, tip, mover, e.left, e.right, params)


def assign_signs(topo: Topology, lengths: dict[int, float], cfg: ConnectorConfig, seed: int) -> dict[int, int]:
    """Random reproducible knob directions; every piece gets >=1 male and >=1 female if possible."""
    rng = np.random.default_rng([seed, 104729])
    signs = {e.id: int(rng.choice([-1, 1])) for e in topo.edges}
    knob_edges = {e.id for e in topo.edges if lengths[e.id] >= cfg.min_edge_length}
    for _ in range(10):
        changed = False
        for f in topo.faces:
            ks = [eid for eid, _ in f.loop if eid in knob_edges]
            if len(ks) < 2:
                continue
            male = [eid for eid in ks if (topo.edges[eid].right if signs[eid] > 0 else topo.edges[eid].left) == f.id]
            if len(male) == 0 or len(male) == len(ks):
                eid = ks[int(rng.integers(len(ks)))]
                signs[eid] = -signs[eid]
                changed = True
        if not changed:
            break
    return signs


def edge_length(surf: RevolutionSurface, e: Edge) -> float:
    p = base_path(surf, e, 200)
    return float(np.linalg.norm(np.diff(p, axis=0), axis=1).sum())
