"""Puzzle topology on a surface of revolution.

Layout = one polar cap piece at each pole + ``rows`` rings of pieces between
them.  Rings may have different column counts (adjacent rings with different
counts produce T-junctions, whose azimuth offsets are optimised so no tiny
edges appear).  Every edge is stored once and referenced by both faces.

Orientation convention: (phi, s) is right-handed with respect to the outward
normal, so a face loop that is counter-clockwise seen from outside is
counter-clockwise in the (phi, s) plane.  A face traverses an edge forward
iff it is that edge's *left* face.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .config import LayoutConfig
from .surface import RevolutionSurface

TWO_PI = 2 * math.pi


@dataclass
class Vertex:
    id: int
    s: float
    phi: float


@dataclass
class Edge:
    id: int
    kind: str           # 'lat' (along a ring boundary) or 'mer' (along a meridian)
    v0: int
    v1: int
    s0: float
    phi0: float
    s1: float
    phi1: float         # for 'lat' edges phi1 > phi0 (unwrapped)
    left: int = -1      # face on the left (when walking v0->v1 seen from outside)
    right: int = -1


@dataclass
class Face:
    id: int
    kind: str                     # 'cap' or 'ring'
    row: int                      # -1 bottom cap, rows = top cap
    col: int
    s_lo: float
    s_hi: float
    phi_lo: float = 0.0
    phi_hi: float = TWO_PI
    loop: list = field(default_factory=list)   # [(edge_id, forward), ...] CCW from outside
    axis: np.ndarray = None       # insertion / print axis (unit, outward)
    center: np.ndarray = None     # point on the outer surface
    hint: np.ndarray = None       # chart e1 hint (azimuthal direction)
    order: int = -1               # assembly order (0 = first)
    number: int = -1              # printed number (= order + 1)


@dataclass
class Topology:
    vertices: list[Vertex]
    edges: list[Edge]
    faces: list[Face]
    boundaries: list[float]       # s of each ring boundary circle (bottom cap rim ... top cap rim)
    columns: list[int]
    offsets: list[float]

    def neighbors(self, fid: int) -> set[int]:
        out = set()
        for eid, _ in self.faces[fid].loop:
            e = self.edges[eid]
            out.add(e.left if e.right == fid else e.right)
        return out

    def edges_between(self, a: int, b: int) -> list[int]:
        return [eid for eid, _ in self.faces[a].loop
                if {self.edges[eid].left, self.edges[eid].right} == {a, b}]

    @property
    def by_order(self) -> list[Face]:
        return sorted(self.faces, key=lambda f: f.order)

    def summary(self) -> str:
        return (f"{len(self.faces)} pieces = 2 caps + rings {self.columns} "
                f"| {len(self.edges)} edges, {len(self.vertices)} vertices")


# ---------------------------------------------------------------------------
def _adiff(a, b):
    return abs((a - b + math.pi) % TWO_PI - math.pi)


def _ring_layout(surf: RevolutionSurface, rows: int, A: float, cap_scale: float):
    s_cb = surf.s_for_area(cap_scale * A)
    s_ct = surf.s_for_area(cap_scale * A, from_top=True)
    if s_ct - s_cb <= 0:
        return None
    b = np.linspace(s_cb, s_ct, rows + 1)
    cols = []
    for k in range(rows):
        Ak = surf.area_between(b[k], b[k + 1])
        cols.append(max(3, int(round(Ak / A))))
    return list(b), cols


def _score(surf, b, cols, target, A, knob_edge=0.0):
    n = 2 + sum(cols)
    score = 20.0 * abs(n - target)
    h = np.diff(b)
    if knob_edge > 0:
        # every edge should be long enough to carry a connector: cap rims and ring widths
        # (strongly penalised: a piece without interlocking connectors is unusable)
        rims = [(b[0], cols[0]), (b[-1], cols[-1])] + [(b[k], max(cols[k - 1], cols[k])) for k in range(1, len(cols))]
        for sb, c in rims:
            w = TWO_PI * surf.r(sb) / c
            if w < knob_edge:
                score += 60.0 * (knob_edge / w - 1.0) + 25.0
        for hk in h:
            if hk < knob_edge:
                score += 60.0 * (knob_edge / hk - 1.0) + 25.0
    for k, c in enumerate(cols):
        smid = 0.5 * (b[k] + b[k + 1])
        w = TWO_PI * surf.r(smid) / c
        score += math.log(w / h[k]) ** 2
        Ak = surf.area_between(b[k], b[k + 1]) / c
        score += 0.5 * math.log(Ak / A) ** 2
    cap_d = 2 * b[0]
    score += 0.5 * math.log(cap_d / math.sqrt(A)) ** 2
    score += 0.15 * sum(1 for k in range(1, len(cols)) if cols[k] != cols[k - 1])
    return score


def auto_layout(surf: RevolutionSurface, cfg: LayoutConfig, knob_edge: float = 0.0):
    target = cfg.target_pieces
    A0 = surf.total_area / target
    best = None
    for rows in range(1, 40):
        for f in np.geomspace(0.6, 1.6, 81):
            A = A0 * f
            lay = _ring_layout(surf, rows, A, cfg.cap_scale)
            if lay is None:
                continue
            b, cols = lay
            if cfg.rows is not None and rows != cfg.rows:
                continue
            sc = _score(surf, b, cols, target, A0, knob_edge)
            if best is None or sc < best[0]:
                best = (sc, b, cols)
    if best is None:
        raise ValueError("could not find a layout")
    return best[1], best[2]


def _optimise_offset(prev_phis: np.ndarray, n: int, radius: float) -> float:
    """Azimuth offset for a ring of n columns maximising the min gap to prev_phis."""
    best, best_gap = 0.0, -1.0
    for off in np.linspace(0, TWO_PI / n, 721, endpoint=False):
        phis = off + TWO_PI * np.arange(n) / n
        d = np.abs(((phis[:, None] - prev_phis[None, :]) + math.pi) % TWO_PI - math.pi)
        gap = d.min() * radius
        if gap > best_gap + 1e-9:
            best, best_gap = off, gap
    return best


def build_topology(surf: RevolutionSurface, cfg: LayoutConfig, knob_edge: float = 0.0) -> Topology:
    """``knob_edge``: preferred minimum edge length (so every edge can carry a connector)."""
    if cfg.columns is not None:
        cols = list(cfg.columns)
        rows = len(cols)
        A = surf.total_area / (2 + sum(cols))
        b = list(np.linspace(surf.s_for_area(cfg.cap_scale * A),
                             surf.s_for_area(cfg.cap_scale * A, from_top=True), rows + 1))
    else:
        b, cols = auto_layout(surf, cfg, knob_edge)
    rows = len(cols)

    # column azimuth positions per ring: optimised offset, then snap near-coincident
    # boundaries to the previous ring so no edge shorter than min_edge_length appears
    offsets = [0.0]
    ring_phis: list[list[float]] = [list(TWO_PI * np.arange(cols[0]) / cols[0])]
    for k in range(1, rows):
        prev = np.array(ring_phis[k - 1])
        if cols[k] == cols[k - 1]:
            ring_phis.append(list(prev))
            offsets.append(offsets[-1])
            continue
        rad = surf.r(b[k])
        off = _optimise_offset(prev, cols[k], rad)
        offsets.append(off)
        phis = (off + TWO_PI * np.arange(cols[k]) / cols[k]) % TWO_PI
        snapped = []
        for p in phis:
            d = ((prev - p) + math.pi) % TWO_PI - math.pi
            i = int(np.argmin(np.abs(d)))
            snapped.append(float(prev[i]) if abs(d[i]) * rad < cfg.min_edge_length else float(p))
        ring_phis.append(sorted(set(round(x % TWO_PI, 12) for x in snapped)))
        cols[k] = len(ring_phis[k])

    def col_phis(k):
        return ring_phis[k]

    def col_span(k, c):
        lo = ring_phis[k][c]
        hi = ring_phis[k][(c + 1) % cols[k]]
        if hi <= lo:
            hi += TWO_PI
        return lo, hi

    # ---- faces
    faces: list[Face] = []
    bottom = Face(0, "cap", -1, 0, 0.0, b[0])
    faces.append(bottom)
    ring_face = {}
    for k in range(rows):
        for c in range(cols[k]):
            lo, hi = col_span(k, c)
            f = Face(len(faces), "ring", k, c, b[k], b[k + 1], lo, hi)
            ring_face[(k, c)] = f.id
            faces.append(f)
    top = Face(len(faces), "cap", rows, 0, b[-1], surf.length)
    faces.append(top)

    def face_at(k, phi):
        """face of ring k containing azimuth phi (k=-1 bottom cap, k=rows top cap)."""
        if k < 0:
            return bottom.id
        if k >= rows:
            return top.id
        ph = np.array(ring_phis[k])
        rel = (phi - ph) % TWO_PI
        return ring_face[(k, int(np.argmin(rel)))]

    # ---- vertices on each boundary circle j (between ring j-1 and ring j)
    vertices: list[Vertex] = []
    circle_verts: list[list[tuple[float, int]]] = []
    vid_map = {}
    for j in range(rows + 1):
        phis = []
        if j - 1 >= 0:
            phis += col_phis(j - 1)
        if j < rows:
            phis += col_phis(j)
        phis = sorted(set(round(p, 12) for p in phis))
        lst = []
        for p in phis:
            v = Vertex(len(vertices), b[j], p)
            vertices.append(v)
            lst.append((p, v.id))
            vid_map[(j, round(p, 12))] = v.id
        circle_verts.append(lst)

    edges: list[Edge] = []
    # latitude edges
    for j in range(rows + 1):
        lst = circle_verts[j]
        for i in range(len(lst)):
            p0, v0 = lst[i]
            p1, v1 = lst[(i + 1) % len(lst)]
            if p1 <= p0:
                p1 += TWO_PI
            mid = 0.5 * (p0 + p1)
            e = Edge(len(edges), "lat", v0, v1, b[j], p0, b[j], p1)
            e.left = face_at(j, mid)        # above
            e.right = face_at(j - 1, mid)   # below
            edges.append(e)
    # meridian edges
    for k in range(rows):
        for c, p in enumerate(col_phis(k)):
            v0 = vid_map[(k, round(p, 12))]
            v1 = vid_map[(k + 1, round(p, 12))]
            e = Edge(len(edges), "mer", v0, v1, b[k], p, b[k + 1], p)
            e.left = ring_face[(k, (c - 1) % cols[k])]
            e.right = ring_face[(k, c)]
            edges.append(e)

    # ---- face loops
    lat_by_circle = {j: [e for e in edges if e.kind == "lat" and abs(e.s0 - b[j]) < 1e-12]
                     for j in range(rows + 1)}

    def lat_edges_in(j, fid):
        return [e for e in lat_by_circle[j] if fid in (e.left, e.right)]

    def sort_from(es, start_phi):
        return sorted(es, key=lambda e: (e.phi0 - start_phi + 1e-9) % TWO_PI)

    for f in faces:
        if f.kind == "cap" and f.row < 0:
            es = sort_from(lat_edges_in(0, f.id), 0.0)
            f.loop = [(e.id, False) for e in reversed(es)]
        elif f.kind == "cap":
            es = sort_from(lat_edges_in(rows, f.id), 0.0)
            f.loop = [(e.id, True) for e in es]
        else:
            k, lo = f.row, f.phi_lo
            bot = sort_from(lat_edges_in(k, f.id), lo % TWO_PI)
            topes = sort_from(lat_edges_in(k + 1, f.id), lo % TWO_PI)
            mers = [e for e in edges if e.kind == "mer" and f.id in (e.left, e.right)]
            right_m = [e for e in mers if e.left == f.id and _adiff(e.phi0, f.phi_hi) < 1e-9][0]
            left_m = [e for e in mers if e.right == f.id and _adiff(e.phi0, f.phi_lo) < 1e-9][0]
            f.loop = ([(e.id, True) for e in bot] + [(right_m.id, True)] +
                      [(e.id, False) for e in reversed(topes)] + [(left_m.id, False)])

    # ---- axes, centres, chart hints
    for f in faces:
        if f.kind == "cap":
            sgn = -1.0 if f.row < 0 else 1.0
            f.axis = np.array([0, 0, sgn])
            f.center = surf.point(0.0 if sgn < 0 else surf.length, 0.0)
            f.hint = np.array([1.0, 0, 0])
        else:
            sm, pm = 0.5 * (f.s_lo + f.s_hi), 0.5 * (f.phi_lo + f.phi_hi)
            f.axis = surf.normal(sm, pm)
            f.center = surf.point(sm, pm)
            f.hint = np.array([-math.sin(pm), math.cos(pm), 0.0])

    # ---- assembly order: start cap, rings toward the other pole, final cap
    order = []
    if cfg.assembly_start == "top":
        order.append(top.id)
        for k in reversed(range(rows)):
            order += [ring_face[(k, c)] for c in range(cols[k])]
        order.append(bottom.id)
    else:
        order.append(bottom.id)
        for k in range(rows):
            order += [ring_face[(k, c)] for c in range(cols[k])]
        order.append(top.id)
    for i, fid in enumerate(order):
        faces[fid].order = i
        faces[fid].number = i + 1

    # ---- insertion-axis tilt per ring row.
    # The last piece inserted in a ring has both ring neighbours placed before it; it is
    # only locked if a LATER neighbour (next row) has a different insertion axis.  On a
    # cylinder, stacked rows would share the same axis.  Rows are processed in assembly
    # order and tilted toward the *unassembled* pole (the only direction that keeps the
    # insertion path free; verified by the insertion sweep) just enough that the axis
    # elevation differs from the previous row by >= min_axis_separation_deg.
    sep = math.radians(cfg.min_axis_separation_deg)
    tmax = math.radians(cfg.max_axis_tilt_deg)
    ring_rows = list(reversed(range(rows))) if cfg.assembly_start == "top" else list(range(rows))
    toward = -1.0 if cfg.assembly_start == "top" else 1.0      # final pole direction in s
    prev_elev = (math.pi / 2) * (-toward)                        # start cap axis elevation
    row_tilt = {}
    for k in ring_rows:
        sm = 0.5 * (b[k] + b[k + 1])
        n = surf.normal(sm, 0.0)
        e = math.asin(np.clip(n[2], -1, 1)) * (-toward)          # elevation measured toward the start pole
        pe = prev_elev * (-toward)
        need = e - (pe - sep)                                    # tilt toward the final pole needed
        t = float(np.clip(need, 0.0, tmax))
        row_tilt[k] = t
        prev_elev = (e - t) * (-toward)
    for f in faces:
        if f.kind == "ring" and row_tilt.get(f.row, 0.0) > 0:
            sm, pm = 0.5 * (f.s_lo + f.s_hi), 0.5 * (f.phi_lo + f.phi_hi)
            n = surf.normal(sm, pm)
            d = toward * surf.meridian_tangent(sm, pm)
            t = row_tilt[f.row]
            a_ = math.cos(t) * n + math.sin(t) * d
            f.axis = a_ / np.linalg.norm(a_)

    topo = Topology(vertices, edges, faces, list(b), cols, offsets)
    topo.row_tilt_deg = {k: math.degrees(v) for k, v in row_tilt.items()}
    check_topology(topo)
    return topo


def check_topology(t: Topology) -> list[str]:
    """Raise on inconsistent topology; returns list of checks performed."""
    done = []
    use = {}
    for f in t.faces:
        for eid, fwd in f.loop:
            e = t.edges[eid]
            assert f.id in (e.left, e.right), f"face {f.id} not adjacent to edge {eid}"
            assert fwd == (e.left == f.id), f"orientation mismatch face {f.id} edge {eid}"
            use[(eid, fwd)] = use.get((eid, fwd), 0) + 1
    for e in t.edges:
        assert use.get((e.id, True), 0) == 1 and use.get((e.id, False), 0) == 1, \
            f"edge {e.id} must be used once in each direction"
        assert e.left != e.right
    done.append("every edge shared by exactly two faces with opposite orientation")
    # loops closed
    for f in t.faces:
        seq = []
        for eid, fwd in f.loop:
            e = t.edges[eid]
            seq.append((e.v0, e.v1) if fwd else (e.v1, e.v0))
        for (a0, a1), (b0, b1) in zip(seq, seq[1:] + seq[:1]):
            assert a1 == b0, f"face {f.id} loop not closed"
    done.append("all face loops closed")
    chi = len(t.vertices) - len(t.edges) + len(t.faces)
    assert chi == 2, f"Euler characteristic {chi} != 2"
    done.append("Euler characteristic V-E+F = 2 (closed genus-0 surface)")
    return done
