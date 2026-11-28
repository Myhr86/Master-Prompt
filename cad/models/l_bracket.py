"""L-brakett med forsenkede skruehull.

Koordinater: ytre hjørne i origo. Den horisontale vingen går langs +X,
den vertikale langs +Z, og bredden går langs +Y. Forsenkningene ligger
på innsiden av L-en, slik at ytterflatene ligger plant mot underlaget.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import cadquery as cq

from cadlib.rules import csk_cutter, csk_depth, csk_volume_in, min_wall

VIEWS = ("iso", "front")

TITLE = "L-brakett"
LABELS = {
    "length": "Lengde, liggende vinge", "height": "Høyde, stående vinge", "width": "Bredde",
    "thickness": "Tykkelse", "holes_per_leg": "Hull per vinge", "hole_d": "Hulldiameter",
    "csk_d": "Senkediameter", "csk_angle": "Senkevinkel", "inner_fillet": "Innvendig avrunding",
    "nozzle": "Dysediameter", "wall_lines": "Perimeterlinjer (min. vegg)",
}

ADVANCED = {"hole_d", "csk_d", "csk_angle"}  # standardmål for M4, se kommentarer


@dataclass
class Params:
    length: float = 40.0  # horisontal vinge, ytre mål (X)
    height: float = 40.0  # vertikal vinge, ytre mål (Z)
    width: float = 20.0  # bredde (Y)
    thickness: float = 4.0
    holes_per_leg: int = 2
    hole_d: float = 4.5  # M4 klaringshull, ISO 273 "medium"
    csk_d: float = 8.4  # M4 senkehode dk teoretisk maks, ISO 7046-1 / ISO 10642
    csk_angle: float = 90.0  # ISO senkeskrue
    inner_fillet: float = 3.0  # avrunding i innvendig hjørne (styrke)
    nozzle: float = 0.4
    wall_lines: int = 3


def _hole_positions(leg_len: float, p: Params) -> list[float]:
    start = p.thickness + p.inner_fillet
    span = leg_len - start
    n = p.holes_per_leg
    return [start + span * (i + 0.5) / n for i in range(n)]


def check(p: Params) -> list[str]:
    e = []
    mw = min_wall(p.nozzle, p.wall_lines)
    R = p.csk_d / 2
    if p.thickness < mw:
        e.append(f"thickness {p.thickness} < min vegg {mw}")
    if p.hole_d >= p.csk_d:
        e.append("hole_d må være mindre enn csk_d")
    if p.thickness < csk_depth(p.hole_d, p.csk_d, p.csk_angle) + mw:
        e.append(
            f"thickness {p.thickness} for tynn for forsenkning "
            f"({csk_depth(p.hole_d, p.csk_d, p.csk_angle):.2f}) + min vegg {mw}"
        )
    if p.width < p.csk_d + 2 * mw:
        e.append(f"width {p.width} < csk_d + 2*min vegg = {p.csk_d + 2 * mw:.2f}")
    if p.inner_fillet < 0 or p.inner_fillet >= min(p.length, p.height) - p.thickness:
        e.append("inner_fillet utenfor gyldig område")
    if p.holes_per_leg < 0:
        e.append("holes_per_leg < 0")
    for name, L in (("length", p.length), ("height", p.height)):
        if p.holes_per_leg == 0:
            continue
        pitch = (L - p.thickness - p.inner_fillet) / p.holes_per_leg
        if pitch / 2 < R + mw:
            e.append(
                f"{name}={L}: for kort for {p.holes_per_leg} hull "
                f"(kantavstand {pitch / 2 - R:.2f} < {mw})"
            )
        if p.holes_per_leg > 1 and pitch < p.csk_d + mw:
            e.append(f"{name}={L}: hullene overlapper (avstand {pitch:.2f})")
    return e


def build(p: Params) -> cq.Shape:
    L, H, W, t = p.length, p.height, p.width, p.thickness
    prof = cq.Workplane("XZ").polyline([(0, 0), (L, 0), (L, t), (t, t), (t, H), (0, H)]).close()
    body = prof.extrude(-W)  # XZ-planets normal er -Y; negativ ekstrudering gir +Y
    if p.inner_fillet > 0:
        body = body.edges("|Y").edges(cq.selectors.NearestToPointSelector((t, W / 2, t))).fillet(
            p.inner_fillet
        )
    solid = body.val()
    cut = csk_cutter(p.hole_d, p.csk_d, p.csk_angle, t)
    for x in _hole_positions(L, p):  # horisontal vinge, flate z=t, bor i -Z
        solid = solid.cut(cut.translate(cq.Vector(x, W / 2, t)))
    cut_v = cut.rotate(cq.Vector(0, 0, 0), cq.Vector(0, 1, 0), 90)  # -Z -> -X
    for z in _hole_positions(H, p):  # vertikal vinge, flate x=t, bor i -X
        solid = solid.cut(cut_v.translate(cq.Vector(t, W / 2, z)))
    return solid.clean()


def expected_bbox(p: Params):
    return (p.length, p.width, p.height)


def expected_volume(p: Params) -> float:
    t, f = p.thickness, p.inner_fillet
    area = p.length * t + (p.height - t) * t + f * f * (1 - math.pi / 4)
    holes = 2 * p.holes_per_leg * csk_volume_in(t, p.hole_d, p.csk_d, p.csk_angle)
    return area * p.width - holes
