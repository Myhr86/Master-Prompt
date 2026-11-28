"""Stativ for en rund eller firkantet plate (dåpsplate, fat, bilde, skilt) på hylle.

Profilen (sett fra siden) har en fremre kant som holder platens nedre kant, og en bakre
støtte som platen lener seg mot. For runde plater er sporbunnen buet etter platen (vugge),
slik at platen ikke kan rulle sidelengs. Printes liggende på bunnflaten uten support.

Mål kanten på platen der den står i sporet (`plate_thickness`). Har platen en fot eller
er den hul på baksiden, lener den seg mot støtten høyere oppe enn kanten.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import cadquery as cq

from cadlib.rules import min_wall, shoelace
from models.tile_stand import play_tilt

VIEWS = ("iso", "side")
TITLE = "Platestativ"
LABELS = {
    "plate_round": "Rund plate", "plate_size": "Diameter (rund) / høyde (firkantet)",
    "plate_thickness": "Tykkelse på platens kant", "clearance": "Klaring", "angle": "Vinkel",
    "lip_depth": "Dybde på fremre kant", "support_len": "Lengde på bakre støtte",
    "support_t": "Tykkelse på bakre støtte", "width": "Bredde", "floor": "Bunntykkelse",
    "front_wall": "Tykkelse på fremre kant", "base_extra": "Ekstra fot bak", "lead_in": "Fasing",
    "nozzle": "Dysediameter", "wall_lines": "Perimeterlinjer (min. vegg)",
}
ADVANCED = {"floor", "front_wall", "base_extra", "support_t", "lead_in"}


@dataclass
class Params:
    plate_round: bool = True
    plate_size: float = 200.0  # diameter for rund plate, høyde for firkantet; mål platen
    plate_thickness: float = 8.0  # tykkelse på kanten som står i sporet; mål platen
    clearance: float = 1.0  # luft totalt i sporet
    angle: float = 75.0  # grader fra horisontalt (lenevinkel)
    lip_depth: float = 8.0  # hvor høyt fremre kant går opp langs platen (midt på)
    support_len: float = 60.0  # bakre støtte, målt langs platen fra sporbunnen
    support_t: float = 4.0
    width: float = 60.0  # bredde (X)
    floor: float = 3.0
    front_wall: float = 4.0
    base_extra: float = 10.0  # foten går så langt bak tyngdepunkt/støtte
    lead_in: float = 1.0  # fasing på fremre kant og toppen av støtten
    nozzle: float = 0.4
    wall_lines: int = 3


def _geom(p: Params) -> dict:
    a = math.radians(p.angle)
    u, n = (math.cos(a), math.sin(a)), (math.sin(a), -math.cos(a))
    s = p.plate_thickness + p.clearance
    add = lambda P, v, k: (P[0] + k * v[0], P[1] + k * v[1])  # noqa: E731
    p0 = (p.front_wall, p.floor + s * math.cos(a))
    p1 = add(p0, n, s)
    H = p0[1] + p.lip_depth * u[1]
    ft = add(p0, u, p.lip_depth)
    pft = add(p1, u, p.support_len)
    pb = add(p1, n, p.support_t)
    pbt = add(pb, u, p.support_len)
    q = add(pb, u, p.support_t * math.cos(a) / math.sin(a))
    x = add(p1, u, (H - p.floor) / u[1])
    com = add(add(p0, n, s / 2), u, p.plate_size / 2)
    D = max(pbt[0], q[0], com[0]) + p.base_extra
    poly = [(0, 0), (D, 0), (D, p.floor), q, pbt, pft, x, (0, H)]
    return dict(a=a, u=u, n=n, s=s, p0=p0, p1=p1, H=H, ft=ft, pft=pft, pbt=pbt, x=x, com=com, D=D, poly=poly)


def check(p: Params) -> list[str]:
    e = []
    mw = min_wall(p.nozzle, p.wall_lines)
    if not 45 <= p.angle <= 85:
        e.append(f"angle {p.angle} utenfor 45-85")
    for name in ("floor", "front_wall", "support_t"):
        if getattr(p, name) < mw:
            e.append(f"{name} {getattr(p, name)} < min vegg {mw}")
    if min(p.plate_size, p.plate_thickness, p.width, p.lip_depth) <= 0 or p.clearance < 0 or p.base_extra < 0:
        e.append("mål må være positive")
    if e:
        return e
    g = _geom(p)
    if p.support_len * math.sin(g["a"]) <= p.lip_depth * math.sin(g["a"]) + 2:
        e.append("support_len må være tydelig lengre enn lip_depth")
    if p.support_len > 0.8 * p.plate_size:
        e.append(f"support_len {p.support_len} er høyere enn platen (maks ca. {0.8 * p.plate_size:.0f})")
    if not 0 <= p.lead_in <= min(p.front_wall, p.support_t, p.lip_depth) / 2:
        e.append("lead_in for stor")
    if p.plate_round:
        R = p.plate_size / 2 + p.clearance
        half_chord = math.sqrt(max(R * R - (R - p.lip_depth) ** 2, 0))
        if p.width / 2 > 0.95 * half_chord:
            e.append(
                f"width {p.width} for bred for vuggen: maks ca. {2 * 0.95 * half_chord:.0f} mm "
                "med denne platen og lip_depth (øk lip_depth eller reduser width)"
            )
    return e


def build(p: Params) -> cq.Shape:
    g = _geom(p)
    body = cq.Workplane("YZ").polyline(g["poly"]).close().extrude(p.width).val()
    # Sporet: et bånd med tykkelse s mellom fremre kant og støtten; rund = skive (vugge)
    if p.plate_round:
        R = p.plate_size / 2 + p.clearance
        cut = cq.Solid.makeCylinder(R, g["s"], pnt=cq.Vector(p.width / 2, 0, R), dir=cq.Vector(0, 1, 0))
    else:
        big = p.support_len + g["s"] + 10
        cut = cq.Solid.makeBox(p.width + 2, g["s"], big, pnt=cq.Vector(-1, 0, 0))
    cut = cut.rotate(cq.Vector(0, 0, 0), cq.Vector(1, 0, 0), -(90 - p.angle))
    body = body.cut(cut.translate(cq.Vector(0, g["p0"][0], g["p0"][1])))
    if p.lead_in > 0:
        c, u, n = p.lead_in, g["u"], g["n"]
        ft, pft = g["ft"], g["pft"]
        tris = [
            [ft, (ft[0] - c, ft[1]), (ft[0] - c * u[0], ft[1] - c * u[1])],
            [pft, (pft[0] - c * u[0], pft[1] - c * u[1]), (pft[0] + c * n[0], pft[1] + c * n[1])],
        ]
        for tri in tris:
            body = body.cut(cq.Workplane("YZ").workplane(offset=-1).polyline(tri).close().extrude(p.width + 2).val())
    return body.clean()


def expected_bbox(p: Params):
    g = _geom(p)
    c, u, n, pft = p.lead_in, g["u"], g["n"], g["pft"]
    zs = [pt[1] for pt in g["poly"] if pt != pft]
    zs += [pft[1] - c * u[1], pft[1] + c * n[1]] if c > 0 else [pft[1]]
    return (p.width, g["D"], max(zs))


def expected_volume(p: Params):
    if p.plate_round:
        return None  # buet vugge: kontrolleres med gyldighet, vanntetthet og mål
    g = _geom(p)
    area = shoelace(g["poly"]) - shoelace([g["p0"], g["p1"], g["x"], g["ft"]])
    area -= 0.5 * p.lead_in**2 * (math.sin(g["a"]) + 1)
    return p.width * area


def info(p: Params) -> dict:
    g = _geom(p)
    tilt = play_tilt(p.plate_thickness, g["s"], p.support_len - p.lead_in)
    out = {"Sporbredde": f"{g['s']:.2f} mm", "Platen hviler i": f"ca. {p.angle - tilt:.1f}°",
           "Platens toppkant": f"ca. {p.plate_size * math.sin(g['a']) + p.floor:.0f} mm over hylla"}
    if p.plate_round:
        R = p.plate_size / 2 + p.clearance
        out["Vuggen hever seg ut mot sidene"] = f"{R - math.sqrt(R * R - (p.width / 2) ** 2):.1f} mm"
    return out
