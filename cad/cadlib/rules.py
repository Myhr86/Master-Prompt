"""Felles printregler og hjelpefunksjoner."""
from __future__ import annotations

import math

import cadquery as cq


def min_wall(nozzle: float, wall_lines: int) -> float:
    """Minste veggtykkelse = antall perimeterlinjer x dysediameter."""
    return round(nozzle * wall_lines, 3)


def csk_depth(hole_d: float, csk_d: float, csk_angle: float) -> float:
    """Dybde på kjeglen i et forsenket hull."""
    return (csk_d - hole_d) / 2 / math.tan(math.radians(csk_angle / 2))


def csk_cutter(hole_d: float, csk_d: float, csk_angle: float, depth: float) -> cq.Solid:
    """Verktøy for forsenket hull. Flaten ligger i z=0, materialet i -Z."""
    r, R = hole_d / 2, csk_d / 2
    h = csk_depth(hole_d, csk_d, csk_angle)
    cone = cq.Solid.makeCone(R, r, h, pnt=cq.Vector(0, 0, 0), dir=cq.Vector(0, 0, -1))
    cap = cq.Solid.makeCylinder(R, 1.0, pnt=cq.Vector(0, 0, 0), dir=cq.Vector(0, 0, 1))
    shaft = cq.Solid.makeCylinder(r, depth + 2, pnt=cq.Vector(0, 0, 1), dir=cq.Vector(0, 0, -1))
    return cone.fuse(cap).fuse(shaft).clean()


def csk_volume_in(t: float, hole_d: float, csk_d: float, csk_angle: float) -> float:
    """Analytisk volum som et forsenket hull fjerner fra en plate med tykkelse t."""
    r, R = hole_d / 2, csk_d / 2
    h = csk_depth(hole_d, csk_d, csk_angle)
    frustum = math.pi * h / 3 * (R * R + R * r + r * r)
    return frustum + math.pi * r * r * (t - h)


def shoelace(pts: list[tuple[float, float]]) -> float:
    a = 0.0
    for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
        a += x1 * y2 - x2 * y1
    return abs(a) / 2
