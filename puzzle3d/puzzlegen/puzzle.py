"""Puzzle orchestration: surface -> topology -> shared edges -> pieces -> features.

Includes an automatic repair loop: if a piece violates a geometric rule
(self-intersecting outline, feature narrower than ``tolerance.min_feature``
on its outer or inner face), the edge nearest to the defect is modified
(flip knob direction -> re-roll / shrink knob -> remove knob) and the two
affected pieces are rebuilt.  All decisions are seeded, so a given
configuration always reproduces the same puzzle.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field

import numpy as np
import trimesh

from . import features as feat
from .config import PuzzleConfig
from .connectors import EdgeCurve, assign_signs, edge_length, generate_edge
from .mesher import LoopInput, MeshError, PieceMesh, build_piece
from .surface import Chart, RevolutionSurface
from .topology import Face, Topology, build_topology

log = logging.getLogger("puzzlegen")


@dataclass
class EdgeState:
    sign: int
    attempt: int = 0
    knob: bool = True
    flips: int = 0


@dataclass
class Piece:
    face: Face
    base: PieceMesh                 # solid without Boolean features
    mesh: trimesh.Trimesh = None    # final solid (assembly coordinates)
    detents: list = field(default_factory=list)
    dimples: list = field(default_factory=list)
    label_scale: float = 1.0

    @property
    def number(self):
        return self.face.number

    @property
    def axis(self):
        return self.face.axis


class Puzzle:
    def __init__(self, cfg: PuzzleConfig):
        self.cfg = cfg
        self.surf = RevolutionSurface.from_config(cfg.shape)
        self.topo: Topology = build_topology(self.surf, cfg.layout, 1.15 * cfg.connector.min_edge_length)
        self.lengths = {e.id: edge_length(self.surf, e) for e in self.topo.edges}
        signs = assign_signs(self.topo, self.lengths, cfg.connector, cfg.seed)
        self.state = {eid: EdgeState(s) for eid, s in signs.items()}
        self.edges: dict[int, EdgeCurve] = {}
        self.pieces: dict[int, Piece] = {}
        self.repairs: list[str] = []
        for e in self.topo.edges:
            self._gen_edge(e.id)

    # ------------------------------------------------------------ edges
    def _gen_edge(self, eid: int):
        st = self.state[eid]
        ccfg = self.cfg.connector
        if not st.knob:
            import copy
            ccfg = copy.copy(ccfg)
            ccfg.min_edge_length = 1e9
        self.edges[eid] = generate_edge(self.surf, self.topo, self.topo.edges[eid], ccfg,
                                        self.cfg.mesh.edge_spacing, self.cfg.seed, st.sign, st.attempt)

    @property
    def final_face(self) -> Face:
        return max(self.topo.faces, key=lambda f: f.order)

    def chart(self, face: Face) -> Chart:
        return Chart(self.surf, face.center, face.axis, face.hint)

    def loop_input(self, face: Face) -> LoopInput:
        segs = []
        for eid, fwd in face.loop:
            ec = self.edges[eid]
            W = ec.rulings(self.surf, self.topo.faces[ec.mover].axis)
            P = ec.pts
            if not fwd:
                P, W = P[::-1], W[::-1]
            segs.append((P, W))
        return LoopInput(segs)

    # ------------------------------------------------------------ pieces
    def _build_base(self, face: Face, clearance: float, min_feature: float | None = None) -> PieceMesh:
        t = self.cfg.tolerance
        return build_piece(self.surf, self.chart(face), [self.loop_input(face)], self.cfg.shell.thickness,
                           clearance, t.chamfer_outer, t.chamfer_inner, self.cfg.mesh.face_max_area,
                           t.min_feature if min_feature is None else min_feature)

    def _nearest_edge(self, face: Face, loc) -> int:
        ch = self.chart(face)
        best, best_d = None, np.inf
        for eid, _ in face.loop:
            ec = self.edges[eid]
            uv = ch.project(ec.pts)
            d = np.min(np.linalg.norm(uv - np.asarray(loc), axis=1)) if loc is not None else 0.0
            if not ec.has_knob:
                d += 1000.0
            if d < best_d:
                best, best_d = eid, d
        return best

    def build_pieces(self, clearance: float | None = None, max_iter: int = 40) -> dict[int, PieceMesh]:
        """Build base solids for all pieces, repairing edges where needed.

        Repairs modify shared edges, so they are only performed for the main
        clearance; other clearances (calibration) reuse the repaired edges.
        """
        c = self.cfg.tolerance.clearance if clearance is None else clearance
        todo = {f.id for f in self.topo.faces}
        built: dict[int, PieceMesh] = {}
        for it in range(max_iter):
            fails = {}
            for fid in sorted(todo):
                try:
                    built[fid] = self._build_base(self.topo.faces[fid], c)
                except MeshError as err:
                    fails[fid] = err
            if not fails:
                return built
            todo = set()
            touched = set()
            for fid, err in fails.items():
                face = self.topo.faces[fid]
                eid = self._nearest_edge(face, err.location)
                if eid in touched:
                    todo.add(fid)
                    continue
                touched.add(eid)
                st, ec = self.state[eid], self.edges[eid]
                if ec.has_knob and ec.female_face == fid and st.flips == 0:
                    st.sign, st.flips, action = -st.sign, st.flips + 1, "flip knob direction"
                elif ec.has_knob and st.attempt < 4:
                    st.attempt += 1
                    action = f"re-roll/shrink knob (attempt {st.attempt})"
                else:
                    st.knob = False
                    action = "remove knob"
                msg = f"piece #{face.number}: {err} -> edge {eid}: {action}"
                log.info("repair: %s", msg)
                self.repairs.append(msg)
                self._gen_edge(eid)
                e = self.topo.edges[eid]
                todo |= {fid, e.left, e.right}
        raise MeshError(f"could not repair pieces after {max_iter} iterations: "
                        + "; ".join(f"#{self.topo.faces[f].number}: {e}" for f, e in fails.items()))

    # ------------------------------------------------------------ features
    def boss_diameter(self, pm: PieceMesh, face: Face) -> float:
        """Pull-boss diameter limited so the boss stays clear of the piece's own walls
        (small caps can have neighbouring knobs reaching close to the centre)."""
        import shapely
        uv = pm.chart.project(np.asarray(face.center, float)[None])
        d = pm.outline_outer.exterior.distance(shapely.Point(*np.ravel(uv)[:2]))
        dia = min(self.cfg.final_piece.boss_diameter, 2 * (d - 0.8))
        return dia if dia >= 4.0 else 0.0

    def _mid_wall(self, eid):
        """Nominal wall curve of an edge at mid-shell depth."""
        ec = self.edges[eid]
        W = ec.rulings(self.surf, self.topo.faces[ec.mover].axis)
        return self.surf.lift(ec.pts, W, self.cfg.shell.thickness / 2)

    def _detent_positions(self, base: dict[int, PieceMesh], clearance: float):
        """(bump centres per final piece, dimple centres per neighbour)."""
        fp = self.cfg.final_piece
        ff = self.final_face
        T = self.cfg.shell.thickness
        bumps, dimples = [], {}
        if not fp.detents:
            return bumps, dimples
        pm = base[ff.id]
        loop = pm.loops[0]
        hb = clearance + fp.detent_interference
        for si, (eid, _) in enumerate(ff.loop):
            ec = self.edges[eid]
            if not ec.has_knob or ec.tip_index < 0:
                continue
            tip = ec.pts[ec.tip_index]
            k = int(np.argmin(np.linalg.norm(loop.P - tip, axis=1)))
            P, W = loop.P, loop.W
            t = P[(k + 1) % len(P)] - P[k - 1]
            m = np.cross(W[k], t)
            m /= np.linalg.norm(m)                     # into the final piece
            mid = self.surf.lift(P[k:k + 1], W[k:k + 1], T / 2)[0]
            centre = mid - m * (hb - fp.detent_radius)
            # skip a bump that would come close to a *different* wall (crowded small caps)
            other_pts = np.vstack([self._mid_wall(e2) for j, (e2, _) in enumerate(ff.loop) if j != si])
            if len(other_pts) and np.linalg.norm(other_pts - centre, axis=1).min() < fp.detent_radius + hb + 0.8:
                continue
            bumps.append(centre)
            other = ec.left if ec.right == ff.id else ec.right
            dimples.setdefault(other, []).append(centre)
        return bumps, dimples

    def finish_pieces(self, base: dict[int, PieceMesh], clearance: float, numbering=True,
                      label_fn=None, final_features=True) -> dict[int, Piece]:
        cfg = self.cfg
        T = cfg.shell.thickness
        nb = cfg.numbering
        fp = cfg.final_piece
        bumps, dimples = self._detent_positions(base, clearance) if final_features else ([], {})
        out = {}
        for f in self.topo.faces:
            pm = base[f.id]
            m = feat.to_manifold(pm.vertices, pm.faces)
            piece = Piece(f, pm)
            text = label_fn(f) if label_fn else (str(f.number) if numbering and nb.enabled else None)
            if text:
                inner_poly = pm.outline_inner.buffer(-cfg.tolerance.chamfer_inner)
                polys, wh = feat.label_polygons(text, nb.text_height, nb.font, nb.arrow)
                c, scale, _ = feat.label_spot(inner_poly, wh)
                scale = max(scale, 0.55)
                piece.label_scale = scale
                up = self._up_uv(pm.chart, c)
                m = feat.engrave_label(m, pm.chart, text, c, up, nb.text_height * scale, nb.depth, T,
                                       nb.font, nb.arrow)
            if final_features and f.id == self.final_face.id:
                bd = self.boss_diameter(pm, f) if fp.pull_boss else 0.0
                if bd > 0:
                    m = m + feat.pull_boss(f.center, f.axis, bd, fp.boss_height, T)
                self.boss_dia = bd
                if bumps:
                    m = m + feat.detent_spheres(bumps, fp.detent_radius)
                    piece.detents = bumps
            if final_features and f.id in dimples:
                m = m - feat.detent_spheres(dimples[f.id], fp.detent_radius, extra=0.1)
                piece.dimples = dimples[f.id]
            piece.mesh = feat.to_trimesh(m)
            out[f.id] = piece
        return out

    def _up_uv(self, chart: Chart, c_uv):
        """Direction in the chart pointing toward the top pole (for upright labels)."""
        P = chart.lift(np.asarray(c_uv, float)[None], 0.0)[0]
        s, phi, _, _ = self.surf.closest(P[None])
        up3 = self.surf.meridian_tangent(s, phi)[0]
        if np.linalg.norm(up3[:2]) < 1e-6 and abs(up3[2]) > 0.999:   # at a pole
            up3 = chart.e2
        uv = np.array([up3 @ chart.e1, up3 @ chart.e2])
        if np.linalg.norm(uv) < 1e-6:
            uv = np.array([0.0, 1.0])
        return uv / np.linalg.norm(uv)

    # ------------------------------------------------------------ all-in-one
    def build(self) -> dict[int, Piece]:
        t0 = time.time()
        base = self.build_pieces()
        log.info("base pieces built in %.1fs (%d repairs)", time.time() - t0, len(self.repairs))
        t0 = time.time()
        self.pieces = self.finish_pieces(base, self.cfg.tolerance.clearance)
        self.base = base
        log.info("features applied in %.1fs", time.time() - t0)
        return self.pieces
