"""Geometrisk validering av ferdige modeller."""
from __future__ import annotations

from dataclasses import dataclass, field

import cadquery as cq
from OCP.ShapeAnalysis import ShapeAnalysis_FreeBounds
from OCP.TopAbs import TopAbs_EDGE
from OCP.TopExp import TopExp_Explorer


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    bbox: tuple[float, float, float] = (0.0, 0.0, 0.0)
    volume: float = 0.0
    solids: int = 0

    @property
    def ok(self) -> bool:
        return not self.errors


def _free_edge_count(shape: cq.Shape) -> int:
    """Antall frie (åpne) kanter. 0 betyr vanntett skall."""
    fb = ShapeAnalysis_FreeBounds(shape.wrapped, 1e-6, False, False)
    n = 0
    for comp in (fb.GetClosedWires(), fb.GetOpenWires()):
        exp = TopExp_Explorer(comp, TopAbs_EDGE)
        while exp.More():
            n += 1
            exp.Next()
    return n


def validate(
    shape: cq.Shape,
    expected_bbox: tuple[float, float, float] | None = None,
    expected_volume: float | tuple[float, float] | None = None,
    bbox_tol: float = 1e-3,
    vol_rel_tol: float = 1e-4,
) -> Report:
    r = Report()
    solids = shape.Solids()
    r.solids = len(solids)
    if r.solids != 1:
        r.errors.append(f"forventet 1 solid, fikk {r.solids}")
    if not shape.isValid():
        r.errors.append("BRep ugyldig (BRepCheck feilet)")
    fe = _free_edge_count(shape)
    if fe:
        r.errors.append(f"ikke vanntett: {fe} åpne kanter")
    r.volume = shape.Volume()
    if r.volume <= 0:
        r.errors.append(f"volum <= 0 ({r.volume:.3f})")
    bb = shape.BoundingBox()
    r.bbox = (bb.xlen, bb.ylen, bb.zlen)
    if expected_bbox:
        for ax, got, exp in zip("xyz", r.bbox, expected_bbox):
            if abs(got - exp) > bbox_tol:
                r.errors.append(f"bbox {ax}={got:.4f}, forventet {exp:.4f}")
    if isinstance(expected_volume, tuple):
        lo, hi = expected_volume
        if not lo * (1 - vol_rel_tol) <= r.volume <= hi * (1 + vol_rel_tol):
            r.errors.append(f"volum {r.volume:.3f} utenfor analytisk intervall {lo:.3f}-{hi:.3f}")
    elif expected_volume is not None:
        rel = abs(r.volume - expected_volume) / expected_volume
        if rel > vol_rel_tol:
            r.errors.append(
                f"volum {r.volume:.3f} avviker {rel:.2e} fra analytisk {expected_volume:.3f}"
            )
    return r
