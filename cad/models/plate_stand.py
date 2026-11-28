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

from cadlib.rules import MIN_TIP_DEG, min_wall, shoelace, tip_angles
from models.tile_stand import play_tilt

VIEWS = ("iso", "side")
TITLE = "Platestativ"
LABELS = {
    "plate_round": "Rund plate", "plate_size": "Diameter (rund) / høyde (firkantet)",
    "plate_thickness": "Tykkelse på platens kant", "clearance": "Klaring", "angle": "Vinkel",
    "lip_depth": "Dybde på fremre kant", "support_len": "Lengde på bakre støtte",
    "support_t": "Tykkelse på bakre støtte", "width": "Bredde", "floor": "Bunntykkelse",
    "front_wall": "Tykkelse på fremre kant", "base_extra": "Ekstra fot bak", "lead_in": "Fasing",
    "base_corner_r": "Avrunding av foten bak", "support_corner_r": "Avrunding av støtten øverst",
    "front_round": "Avrunding av forkanten",
    "nozzle": "Dysediameter", "wall_lines": "Perimeterlinjer (min. vegg)",
}
ADVANCED = {"floor", "front_wall", "base_extra", "support_t", "lead_in", "front_round"}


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
    base_extra: float = 20.0  # foten går så langt bak platens tyngdepunkt (stabilitet)
    lead_in: float = 1.0  # fasing på sporkantene (fremre kant og toppen av støtten)
    base_corner_r: float = 20.0  # avrundede hjørner bak på foten (sett ovenfra)
    support_corner_r: float = 8.0  # avrundede hjørner øverst på støtten
    front_round: float = 2.0  # avrundet ytre forkant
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
    return dict(a=a, u=u, n=n, s=s, p0=p0, p1=p1, H=H, ft=ft, pft=pft, pbt=pbt, x=x, q=q, com=com, D=D, poly=poly)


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
    back, front = tip_angles(*g["com"], g["D"])
    if min(back, front) < MIN_TIP_DEG:
        e.append(f"ustabil: tåler bare {min(back, front):.0f}° vipping (min. {MIN_TIP_DEG:.0f}°): øk base_extra")
    side = math.degrees(math.atan2(p.width / 2, g["com"][1]))
    if side < MIN_TIP_DEG:
        e.append(f"ustabil sideveis: tåler bare {side:.0f}° (min. {MIN_TIP_DEG:.0f}°): øk width")
    if not 0 <= p.base_corner_r <= min(p.width / 2, g["D"] - g["q"][0] - 0.5):
        e.append(f"base_corner_r må være 0-{min(p.width / 2, g['D'] - g['q'][0] - 0.5):.0f}")
    if not 0 <= p.support_corner_r <= min(p.width / 2 - 0.5, (p.support_len - p.lip_depth) / 2):
        e.append("support_corner_r for stor for støtten")
    if not 0 <= p.front_round <= min(p.front_wall - p.lead_in - 0.5, g["H"] - p.floor):
        e.append(f"front_round må være 0-{max(p.front_wall - p.lead_in - 0.5, 0):.1f}")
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
    near = lambda pt: cq.selectors.NearestToPointSelector(pt)  # noqa: E731
    wp = cq.Workplane().add(body)
    if p.base_corner_r > 0:  # hjørnene bak på foten, sett ovenfra
        for xx in (0, p.width):
            wp = cq.Workplane().add(wp.edges("|Z").edges(near((xx, g["D"], p.floor / 2))).fillet(p.base_corner_r).val())
    if p.support_corner_r > 0:  # toppen av støtten, i støttens plan
        mid = ((g["pft"][0] + g["pbt"][0]) / 2, (g["pft"][1] + g["pbt"][1]) / 2)
        for xx in (0, p.width):
            wp = cq.Workplane().add(wp.edges(near((xx, *mid))).fillet(p.support_corner_r).val())
    if p.front_round > 0:
        wp = cq.Workplane().add(wp.edges("|X").edges(near((p.width / 2, 0, g["H"]))).fillet(p.front_round).val())
    body = wp.val()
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
    """Analytisk volum (intervall pga. overlapp mellom fasing og hjørneavrunding på støtten)."""
    if p.plate_round:
        return None  # buet vugge: kontrolleres med gyldighet, vanntetthet og mål
    g = _geom(p)
    k = 1 - math.pi / 4  # areal fjernet av en 90°-avrunding er k*r^2
    area = shoelace(g["poly"]) - shoelace([g["p0"], g["p1"], g["x"], g["ft"]])
    area -= 0.5 * p.lead_in**2 * (math.sin(g["a"]) + 1)
    v = p.width * area
    v -= 2 * k * p.base_corner_r**2 * p.floor
    v -= k * p.front_round**2 * p.width
    v -= 2 * k * p.support_corner_r**2 * p.support_t
    overlap = p.lead_in**2 * p.support_corner_r  # fasing og avrunding fjerner noe av det samme
    return (v, v + overlap)


def info(p: Params) -> dict:
    g = _geom(p)
    tilt = play_tilt(p.plate_thickness, g["s"], p.support_len - p.lead_in)
    back = tip_angles(*g["com"], g["D"])[0]
    out = {"Sporbredde": f"{g['s']:.2f} mm", "Platen hviler i": f"ca. {p.angle - tilt:.1f}°",
           "Tåler vipping bakover": f"{back:.0f}° før den velter",
           "Tåler vipping sideveis": f"{math.degrees(math.atan2(p.width / 2, g['com'][1])):.0f}°",
           "Platens toppkant": f"ca. {p.plate_size * math.sin(g['a']) + p.floor:.0f} mm over hylla"}
    if p.plate_round:
        R = p.plate_size / 2 + p.clearance
        out["Vuggen hever seg ut mot sidene"] = f"{R - math.sqrt(R * R - (p.width / 2) ** 2):.1f} mm"
    return out
