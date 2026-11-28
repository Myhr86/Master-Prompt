"""Holder med ett eller flere skråstilte spor for flate gjenstander (fliser, kort, skilt, plater).

Generell utgave av flisstativet: tykkelse, antall spor og vinkel kan velges fritt.
Sporene er åpne i begge sider. Printes stående på bunnflaten uten support.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import cadquery as cq

from cadlib.rules import MIN_TIP_DEG, min_wall, shoelace, tip_angles
from models.tile_stand import play_tilt

VIEWS = ("iso", "side")
TITLE = "Holder med spor"
LABELS = {
    "item_thickness": "Tykkelse på gjenstanden", "item_height": "Høyde på gjenstanden",
    "clearance": "Klaring", "angle": "Vinkel gjenstanden hviler i", "slots": "Antall spor",
    "divider": "Skillevegg mellom spor", "slot_depth": "Spordybde", "width": "Bredde",
    "lead_in": "Fasing på sporkanter", "compensate_play": "Kompenser for slark", "floor": "Bunntykkelse",
    "front_wall": "Frontvegg", "back_wall": "Bakvegg", "nozzle": "Dysediameter",
    "wall_lines": "Perimeterlinjer (min. vegg)",
}
ADVANCED = {"compensate_play", "floor", "front_wall", "back_wall"}


@dataclass
class Params:
    item_thickness: float = 8.0  # mål gjenstanden med skyvelære (med maling/lakk)
    item_height: float = 20.0  # høyden på gjenstanden når den står
    clearance: float = 0.6  # luft totalt i sporet; bekreft med clearance_coupon
    angle: float = 70.0  # vinkelen gjenstanden HVILER i (grader fra horisontalt)
    slots: int = 1
    divider: float = 3.0  # vinkelrett tykkelse på veggen mellom sporene
    slot_depth: float = 6.0  # hvor langt gjenstanden står ned i sporet (langs gjenstanden)
    width: float = 20.0  # bredde (X)
    lead_in: float = 1.0  # fasing på sporets øvre kanter
    compensate_play: bool = True
    floor: float = 2.0
    front_wall: float = 3.0
    back_wall: float = 3.0
    nozzle: float = 0.4
    wall_lines: int = 3


def _geom(p: Params) -> dict:
    s = p.item_thickness + p.clearance
    slot_angle = p.angle
    for _ in range(30):
        a = math.radians(slot_angle)
        back_len = (p.slot_depth * math.sin(a) + s * math.cos(a)) / math.sin(a) - p.lead_in
        tilt = play_tilt(p.item_thickness, s, max(back_len, 0.1))
        if not p.compensate_play or abs(p.angle + tilt - slot_angle) < 1e-9:
            break
        slot_angle = p.angle + tilt
    a = math.radians(slot_angle)
    u, n = (math.cos(a), math.sin(a)), (math.sin(a), -math.cos(a))
    p0 = (p.front_wall, p.floor + s * math.cos(a))
    p1 = (p0[0] + s * n[0], p0[1] + s * n[1])
    H = p0[1] + p.slot_depth * u[1]
    ft = (p0[0] + (H - p0[1]) / u[1] * u[0], H)
    bt = (p1[0] + (H - p1[1]) / u[1] * u[0], H)
    pitch = (s + p.divider) / math.sin(a)  # horisontal avstand mellom spor
    ra = math.radians(slot_angle - play_tilt(p.item_thickness, s, max((H - p1[1]) / u[1] - p.lead_in, 0.1)))
    com_front = (p1[0] - p.item_thickness / 2 * math.sin(ra) + p.item_height / 2 * math.cos(ra),
                 p1[1] + p.item_height / 2 * math.sin(ra))
    D = bt[0] + (p.slots - 1) * pitch + p.back_wall
    back_len = (H - p1[1]) / u[1] - p.lead_in
    tilt = play_tilt(p.item_thickness, s, back_len)
    com_back = (com_front[0] + (p.slots - 1) * pitch, com_front[1])
    return dict(a=a, slot_angle=slot_angle, s=s, u=u, n=n, p0=p0, p1=p1, H=H, ft=ft, bt=bt,
                pitch=pitch, D=D, tilt=tilt, rest=slot_angle - tilt, com_front=com_front, com_back=com_back)


def check(p: Params) -> list[str]:
    e = []
    mw = min_wall(p.nozzle, p.wall_lines)
    if not 45 <= p.angle <= 85:
        e.append(f"angle {p.angle} utenfor 45-85")
    if p.slots < 1:
        e.append("slots må være minst 1")
    for name in ("floor", "front_wall", "back_wall", "divider"):
        if getattr(p, name) < mw:
            e.append(f"{name} {getattr(p, name)} < min vegg {mw}")
    if p.item_thickness <= 0 or p.item_height <= 0 or p.clearance < 0 or p.width <= 0:
        e.append("mål må være positive")
    if not 0 < p.slot_depth < p.item_height / 2:
        e.append("slot_depth må være mellom 0 og halve høyden på gjenstanden")
    if e:
        return e
    g = _geom(p)
    limits = [p.slot_depth / 3, p.back_wall - mw]
    if p.slots > 1:
        limits.append((p.divider / math.sin(g["a"]) - mw) / 2)
    if not 0 <= p.lead_in <= min(limits):
        e.append(f"lead_in {p.lead_in} for stor for veggene")
    if g["slot_angle"] > 85:
        e.append(f"sporet må vinkles {g['slot_angle']:.1f} grader: øk slot_depth eller reduser clearance")
    tip = min(tip_angles(*g["com_back"], g["D"])[0], tip_angles(*g["com_front"], g["D"])[1])
    if tip < MIN_TIP_DEG:
        e.append(f"ustabil: tåler bare {tip:.0f}° vipping (min. {MIN_TIP_DEG:.0f}°); bruk Platestativ for store gjenstander")
    return e


def _cutters(p: Params, g: dict):
    big = (g["H"] - p.floor) / g["u"][1] + g["s"] + 5
    for k in range(p.slots):
        dy = k * g["pitch"]
        slot = cq.Solid.makeBox(p.width + 2, g["s"], big, pnt=cq.Vector(-1, 0, 0))
        slot = slot.rotate(cq.Vector(0, 0, 0), cq.Vector(1, 0, 0), -(90 - g["slot_angle"]))
        yield slot.translate(cq.Vector(0, g["p0"][0] + dy, g["p0"][1]))
        if p.lead_in > 0:
            c = p.lead_in
            for (y, z), side in ((g["ft"], -1), (g["bt"], 1)):
                y += dy
                along = (-g["u"][0], -g["u"][1])  # ned langs sporveggen
                tri = [(y, z), (y + side * c, z), (y + along[0] * c, z + along[1] * c)]
                yield cq.Workplane("YZ").workplane(offset=-1).polyline(tri).close().extrude(p.width + 2).val()


def build(p: Params) -> cq.Shape:
    g = _geom(p)
    solid = cq.Solid.makeBox(p.width, g["D"], g["H"])
    for c in _cutters(p, g):
        solid = solid.cut(c)
    return solid.clean()


def expected_bbox(p: Params):
    g = _geom(p)
    return (p.width, g["D"], g["H"])


def expected_volume(p: Params) -> float:
    g = _geom(p)
    slot = shoelace([g["p0"], g["p1"], g["bt"], g["ft"]])
    chamfer = 2 * 0.5 * p.lead_in**2 * math.sin(g["a"])
    return p.width * (g["D"] * g["H"] - p.slots * (slot + chamfer))


def info(p: Params) -> dict:
    g = _geom(p)
    return {"Sporbredde": f"{g['s']:.2f} mm", "Sporvinkel": f"{g['slot_angle']:.1f}°",
            "Gjenstanden hviler i": f"{g['rest']:.1f}°",
            "Synlig høyde": f"ca. {p.item_height - p.slot_depth:.0f} mm",
            "Tåler vipping bakover": f"{tip_angles(*g['com_back'], g['D'])[0]:.0f}° før den velter"}
