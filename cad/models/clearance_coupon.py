"""Testbit for klaring: rette spor med bredde tile_thickness + clearance.

Sporene er åpne foran og bak. Ved hvert spor (til venstre for det) er det
1, 2, 3 ... prikker på toppen. Prikk nr. i hører til clearances[i-1].
Velg det sporet der flisen sitter godt uten å måtte presses inn.
"""
from __future__ import annotations

from dataclasses import dataclass

import cadquery as cq

from cadlib.rules import min_wall

VIEWS = ("iso", "front")

TITLE = "Klaringstest"
LABELS = {
    "tile_thickness": "Flistykkelse (med maling)", "clearances": "Klaringer å teste",
    "slot_depth": "Spordybde", "floor": "Bunntykkelse", "wall": "Veggtykkelse", "depth": "Dybde",
    "dot_d": "Prikkdiameter", "dot_depth": "Prikkdybde", "nozzle": "Dysediameter",
    "wall_lines": "Perimeterlinjer (min. vegg)",
}

ADVANCED = {"floor", "wall", "depth", "dot_d", "dot_depth"}


@dataclass
class Params:
    tile_thickness: float = 8.0
    clearances: tuple[float, ...] = (0.4, 0.6, 0.8, 1.0, 1.2)
    slot_depth: float = 5.0
    floor: float = 1.5
    wall: float = 3.0
    depth: float = 12.0  # Y
    dot_d: float = 1.2
    dot_depth: float = 0.6
    nozzle: float = 0.4
    wall_lines: int = 3


def _length(p: Params) -> float:
    return p.wall + sum(p.tile_thickness + c + p.wall for c in p.clearances)


def check(p: Params) -> list[str]:
    e = []
    mw = min_wall(p.nozzle, p.wall_lines)
    if p.wall < mw or p.floor < mw:
        e.append(f"wall/floor < min vegg {mw}")
    if not p.clearances or any(c < 0 for c in p.clearances):
        e.append("clearances må være >= 0")
    n = len(p.clearances)
    if n * (p.dot_d + 0.8) + 0.8 > p.depth:
        e.append("for mange spor til at prikkene får plass i depth")
    if p.dot_d > p.wall - 2 * p.nozzle or p.dot_depth >= p.slot_depth + p.floor:
        e.append("prikkene er for store i forhold til veggen")
    return e


def build(p: Params) -> cq.Shape:
    H = p.floor + p.slot_depth
    solid = cq.Solid.makeBox(_length(p), p.depth, H)
    x = p.wall
    for i, c in enumerate(p.clearances):
        s = p.tile_thickness + c
        solid = solid.cut(cq.Solid.makeBox(s, p.depth + 2, p.slot_depth + 1, pnt=cq.Vector(x, -1, p.floor)))
        cx = x - p.wall / 2
        pitch = p.depth / (i + 2)
        for k in range(i + 1):
            dot = cq.Solid.makeCylinder(p.dot_d / 2, p.dot_depth + 1, pnt=cq.Vector(cx, pitch * (k + 1), H - p.dot_depth))
            solid = solid.cut(dot)
        x += s + p.wall
    return solid.clean()


def expected_bbox(p: Params):
    return (_length(p), p.depth, p.floor + p.slot_depth)


def expected_volume(p: Params) -> float:
    import math

    v = _length(p) * p.depth * (p.floor + p.slot_depth)
    v -= sum((p.tile_thickness + c) * p.depth * p.slot_depth for c in p.clearances)
    n = len(p.clearances)
    v -= n * (n + 1) / 2 * math.pi * (p.dot_d / 2) ** 2 * p.dot_depth
    return v


def info(p: Params) -> dict:
    return {f"{i + 1} prikk{'er' if i else ''}": f"{c} mm klaring" for i, c in enumerate(p.clearances)}
