"""Stativ for én flis, skråstilt i en gitt vinkel.

Profilen ligger i YZ-planet: fronten er y=0, og flisen lener bakover mot +Y.
Stativet ekstruderes langs X (bredden). Sporet er åpent i begge sider, så
flisens bredde påvirker ikke passformen. Bare tykkelse og klaring er kritiske.

Print stativet stående på bunnflaten (z=0). Sporveggene heller (90 - angle)
grader fra vertikal, så de printes uten support.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import cadquery as cq

from cadlib.rules import min_wall, shoelace

VIEWS = ("iso", "side")


@dataclass
class Params:
    tile_thickness: float = 8.0  # oppgitt av bruker; mål flisen med skyvelære
    tile_height: float = 20.0  # oppgitt av bruker
    clearance: float = 0.3  # IKKE BEKREFTET: velg verdi fra clearance_coupon
    angle: float = 70.0  # grader fra horisontalt, oppgitt av bruker
    slot_depth: float = 6.0  # hvor langt flisen står ned i sporet (langs flisen)
    width: float = 20.0  # stativets bredde (X)
    floor: float = 2.0  # materiale under laveste punkt i sporet
    front_wall: float = 3.0
    back_wall: float = 3.0
    nozzle: float = 0.4
    wall_lines: int = 3


def _geom(p: Params) -> dict:
    a = math.radians(p.angle)
    u = (math.cos(a), math.sin(a))  # oppover langs flisen
    n = (math.sin(a), -math.cos(a))  # tvers av sporet, bakover og ned
    s = p.tile_thickness + p.clearance
    p0 = (p.front_wall, p.floor + s * math.cos(a))  # nedre punkt på fremre sporvegg
    p1 = (p0[0] + s * n[0], p0[1] + s * n[1])  # laveste punkt i sporet
    H = p0[1] + p.slot_depth * u[1]
    front_top = (p0[0] + (H - p0[1]) / u[1] * u[0], H)
    back_top = (p1[0] + (H - p1[1]) / u[1] * u[0], H)
    D = back_top[0] + p.back_wall
    # Flisens tyngdepunkt, sett fra siden
    com = (p0[0] + s / 2 * n[0] + p.tile_height / 2 * u[0], p0[1] + s / 2 * n[1] + p.tile_height / 2 * u[1])
    return dict(a=a, u=u, n=n, s=s, p0=p0, p1=p1, H=H, D=D, front_top=front_top, back_top=back_top, com=com)


def check(p: Params) -> list[str]:
    e = []
    mw = min_wall(p.nozzle, p.wall_lines)
    if not 45 <= p.angle <= 90:
        e.append(f"angle {p.angle} utenfor 45-90")
    for name in ("floor", "front_wall", "back_wall"):
        if getattr(p, name) < mw:
            e.append(f"{name} {getattr(p, name)} < min vegg {mw}")
    if p.clearance < 0:
        e.append("clearance < 0")
    if not 0 < p.slot_depth < p.tile_height / 2:
        e.append(f"slot_depth {p.slot_depth} må være mellom 0 og halve flishøyden")
    if p.tile_thickness <= 0 or p.tile_height <= 0:
        e.append("flismål må være > 0")
    if not e:
        g = _geom(p)
        if not 0 < g["com"][0] < g["D"]:
            e.append(f"ustabil: flisens tyngdepunkt (y={g['com'][0]:.1f}) utenfor foten (0-{g['D']:.1f})")
    return e


def build(p: Params) -> cq.Shape:
    g = _geom(p)
    block = cq.Solid.makeBox(p.width, g["D"], g["H"])
    big = (g["H"] - p.floor) / g["u"][1] + g["s"] + 5
    slot = cq.Solid.makeBox(p.width + 2, g["s"], big, pnt=cq.Vector(-1, 0, 0))
    slot = slot.rotate(cq.Vector(0, 0, 0), cq.Vector(1, 0, 0), -(90 - p.angle))
    slot = slot.translate(cq.Vector(0, g["p0"][0], g["p0"][1]))
    return block.cut(slot).clean()


def expected_bbox(p: Params):
    g = _geom(p)
    return (p.width, g["D"], g["H"])


def expected_volume(p: Params) -> float:
    g = _geom(p)
    slot_area = shoelace([g["p0"], g["p1"], g["back_top"], g["front_top"]])
    return p.width * (g["D"] * g["H"] - slot_area)


def info(p: Params) -> str:
    g = _geom(p)
    return f"spor={g['s']:.2f} synlig_flis={p.tile_height - p.slot_depth:.1f}"
