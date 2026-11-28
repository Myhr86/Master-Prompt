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

from cadlib.rules import MIN_TIP_DEG, min_wall, shoelace, tip_angles

VIEWS = ("iso", "side")

TITLE = "Flisstativ"
LABELS = {
    "tile_thickness": "Flistykkelse (med maling)", "tile_height": "Flishøyde", "clearance": "Klaring",
    "angle": "Vinkel flisen hviler i", "compensate_play": "Kompenser for slark",
    "lead_in": "Fasing på sporkanter", "slot_depth": "Spordybde", "width": "Bredde", "floor": "Bunntykkelse",
    "front_wall": "Frontvegg", "back_wall": "Bakvegg", "nozzle": "Dysediameter",
    "wall_lines": "Perimeterlinjer (min. vegg)",
}

ADVANCED = {"compensate_play", "floor", "front_wall", "back_wall", "width", "tile_height"}


@dataclass
class Params:
    tile_thickness: float = 8.0  # oppgitt av bruker; mål flisen med skyvelære
    tile_height: float = 20.0  # oppgitt av bruker
    clearance: float = 0.6  # luft totalt i sporet; bekreft med clearance_coupon
    angle: float = 70.0  # vinkelen flisen HVILER i (grader fra horisontalt), oppgitt av bruker
    compensate_play: bool = True  # vinkle sporet litt mer så flisen hviler på `angle` tross klaring
    lead_in: float = 1.0  # fasing på sporets øvre kanter, så malingen ikke ripes
    slot_depth: float = 6.0  # hvor langt flisen står ned i sporet (langs flisen)
    width: float = 20.0  # stativets bredde (X)
    floor: float = 2.0  # materiale under laveste punkt i sporet
    front_wall: float = 3.0
    back_wall: float = 3.0
    nozzle: float = 0.4
    wall_lines: int = 3


def _slot(p: Params, slot_angle: float) -> dict:
    a = math.radians(slot_angle)
    u = (math.cos(a), math.sin(a))  # oppover langs sporet
    n = (math.sin(a), -math.cos(a))  # tvers av sporet, bakover og ned
    s = p.tile_thickness + p.clearance
    p0 = (p.front_wall, p.floor + s * math.cos(a))  # nedre punkt på fremre sporvegg
    p1 = (p0[0] + s * n[0], p0[1] + s * n[1])  # laveste punkt i sporet
    H = p0[1] + p.slot_depth * u[1]
    front_top = (p0[0] + (H - p0[1]) / u[1] * u[0], H)
    back_top = (p1[0] + (H - p1[1]) / u[1] * u[0], H)
    D = back_top[0] + p.back_wall
    back_len = (H - p1[1]) / u[1] - p.lead_in  # bakvegg fra bunn til fasingen (støttepunkt)
    return dict(slot_angle=slot_angle, u=u, n=n, s=s, p0=p0, p1=p1, H=H, D=D,
                front_top=front_top, back_top=back_top, back_len=back_len)


def play_tilt(t: float, s: float, back_len: float) -> float:
    """Hvor mange grader flisen faller bakover i sporet pga. klaring.

    Flisen hviler med bakre underkant på sporbunnen, fremre underkant mot fremre
    vegg og baksiden mot bakveggens overkant: t*cos(d) + back_len*tan(d) = s.
    """
    if s <= t:
        return 0.0
    lo, hi = 0.0, math.radians(45)
    for _ in range(60):
        mid = (lo + hi) / 2
        if t * math.cos(mid) + back_len * math.tan(mid) < s:
            lo = mid
        else:
            hi = mid
    return math.degrees(lo)


def _geom(p: Params) -> dict:
    slot_angle = p.angle
    for _ in range(20):  # fastpunkt: sporvinkel = ønsket vinkel + helning pga. klaring
        g = _slot(p, slot_angle)
        tilt = play_tilt(p.tile_thickness, g["s"], g["back_len"])
        if not p.compensate_play:
            break
        new = p.angle + tilt
        if abs(new - slot_angle) < 1e-9:
            break
        slot_angle = new
    g = _slot(p, slot_angle)
    g["tilt"] = play_tilt(p.tile_thickness, g["s"], g["back_len"])
    g["rest_angle"] = slot_angle - g["tilt"]
    a = math.radians(g["rest_angle"])
    u = (math.cos(a), math.sin(a))
    # Flisens tyngdepunkt (fra siden), med bakre underkant ved laveste sporpunkt
    g["com"] = (g["p1"][0] - p.tile_thickness / 2 * math.sin(a) + p.tile_height / 2 * u[0],
                g["p1"][1] + p.tile_height / 2 * u[1])
    return g


def check(p: Params) -> list[str]:
    e = []
    mw = min_wall(p.nozzle, p.wall_lines)
    if not 45 <= p.angle <= 85:
        e.append(f"angle {p.angle} utenfor 45-85")
    if not 0 <= p.lead_in <= min(p.back_wall - mw, p.slot_depth / 3):
        e.append(f"lead_in {p.lead_in} må være 0 til min(back_wall - min vegg, slot_depth/3)")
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
        if g["slot_angle"] > 85:
            e.append(
                f"sporet må vinkles {g['slot_angle']:.1f} grader for å kompensere for klaringen "
                f"({g['tilt']:.1f} grader slark): øk slot_depth eller reduser clearance"
            )
        back, front = tip_angles(*g["com"], g["D"])
        if min(back, front) < MIN_TIP_DEG:
            e.append(
                f"ustabil: tåler bare {min(back, front):.0f}° vipping (min. {MIN_TIP_DEG:.0f}°). "
                f"Flisens tyngdepunkt y={g['com'][0]:.0f} mm, foten 0-{g['D']:.0f} mm. Bruk Platestativ for store fliser"
            )
    return e


def build(p: Params) -> cq.Shape:
    g = _geom(p)
    block = cq.Solid.makeBox(p.width, g["D"], g["H"])
    big = (g["H"] - p.floor) / g["u"][1] + g["s"] + 5
    slot = cq.Solid.makeBox(p.width + 2, g["s"], big, pnt=cq.Vector(-1, 0, 0))
    slot = slot.rotate(cq.Vector(0, 0, 0), cq.Vector(1, 0, 0), -(90 - g["slot_angle"]))
    slot = slot.translate(cq.Vector(0, g["p0"][0], g["p0"][1]))
    wp = cq.Workplane().add(block.cut(slot).clean())
    if p.lead_in > 0:
        for y, _ in (g["front_top"], g["back_top"]):
            wp = wp.edges(cq.selectors.NearestToPointSelector((p.width / 2, y, g["H"]))).chamfer(p.lead_in)
            wp = cq.Workplane().add(wp.val())
    return wp.val().clean()


def expected_bbox(p: Params):
    g = _geom(p)
    return (p.width, g["D"], g["H"])


def expected_volume(p: Params) -> float:
    g = _geom(p)
    slot_area = shoelace([g["p0"], g["p1"], g["back_top"], g["front_top"]])
    chamfers = 2 * 0.5 * p.lead_in**2 * math.sin(math.radians(g["slot_angle"]))
    return p.width * (g["D"] * g["H"] - slot_area - chamfers)


def info(p: Params) -> dict:
    g = _geom(p)
    return {
        "Sporbredde": f"{g['s']:.2f} mm",
        "Sporvinkel": f"{g['slot_angle']:.1f}°",
        "Flisen hviler i": f"{g['rest_angle']:.1f}°",
        "Synlig flis": f"ca. {p.tile_height - p.slot_depth:.0f} mm",
        "Tåler vipping bakover": f"{tip_angles(*g['com'], g['D'])[0]:.0f}° før den velter",
    }
