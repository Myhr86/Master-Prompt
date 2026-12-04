"""Lett, buet stativ for flis eller plate: tynn bunnplate med midje og en buet støtte med hull.

Bunnplaten er bred foran (sporet) og bak (føttene), med buede utsparinger på sidene. Støtten
bak er en smal bue med et rundt hull og en ribbe bak for stivhet. Bruker mye mindre plast enn
Platestativ. Printes liggende på bunnplaten uten support: støtten heller (90 - angle) grader.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import cadquery as cq

from cadlib.rules import MIN_TIP_DEG, min_wall, tip_angles
from models.tile_stand import play_tilt

VIEWS = ("iso", "side")
TITLE = "Flisstativ, buet (lett)"
LABELS = {
    "plate_size": "Flisens høyde", "plate_thickness": "Flistykkelse (med maling)", "clearance": "Klaring",
    "angle": "Vinkel", "width": "Bredde på foten", "base_t": "Tykkelse på bunnplaten",
    "waist": "Midje (smaleste bredde)", "front_bar": "Dybde på fremre del", "foot": "Dybde på føttene bak",
    "base_extra": "Ekstra fot bak", "lip_depth": "Dybde på sporet", "front_wall": "Fremre kant",
    "ridge_t": "Bakkant av sporet", "support_len": "Høyde på støtten (langs flisen)",
    "support_w": "Bredde på støtten", "support_t": "Tykkelse på støtten", "hole_rim": "Kant rundt hullet",
    "edge_round": "Avrunding av sporets kanter", "fin_t": "Tykkelse på ribben", "hole": "Hull i støtten", "teardrop": "Dråpeformet hull (printes uten support)", "lead_in": "Fasing foran", "round": "Avrunding av hjørner",
    "nozzle": "Dysediameter", "wall_lines": "Perimeterlinjer (min. vegg)",
}
ADVANCED = {"edge_round", "front_bar", "foot", "front_wall", "ridge_t", "support_t", "hole_rim", "fin_t", "lead_in", "round", "base_t"}


@dataclass
class Params:
    plate_size: float = 200.0  # flisens høyde når den står (20x20 cm flis = 200)
    plate_thickness: float = 8.0  # mål flisen med maling
    clearance: float = 0.6  # luft totalt i sporet; bekreft med clearance_coupon
    angle: float = 70.0  # grader fra horisontalt
    width: float = 110.0  # bredde på foten (X)
    base_t: float = 3.0  # tykkelse på bunnplaten
    waist: float = 36.0  # smaleste bredde midt på foten
    front_bar: float = 24.0  # dybde på den brede delen foran (sporet står her)
    foot: float = 14.0  # dybde på føttene bak
    base_extra: float = 35.0  # foten går så langt bak flisens tyngdepunkt
    lip_depth: float = 7.0  # hvor høyt sporets fremre kant går opp langs flisen
    front_wall: float = 3.0
    ridge_t: float = 3.0  # bakkanten av sporet (hele bredden)
    support_len: float = 85.0  # støtten, målt langs flisen fra sporbunnen
    support_w: float = 64.0  # bredden på støttebuen
    support_t: float = 3.0
    hole_rim: float = 7.0  # materiale rundt hullet i støtten
    hole: bool = True  # rundt hull i støtten (av = hel støtte)
    teardrop: bool = False  # valgfritt: spiss topp på hullet (45°) for mindre overheng
    fin_t: float = 4.0  # ribbe bak støtten
    lead_in: float = 1.0  # fasing på sporets fremre kant
    round: float = 6.0  # avrunding av hjørner på bunnplaten (og sporets hjørner foran)
    edge_round: float = 1.5  # avrunding av toppkantene på sporet
    nozzle: float = 0.4
    wall_lines: int = 3


def _geom(p: Params) -> dict:
    a = math.radians(p.angle)
    u, n = (math.cos(a), math.sin(a)), (math.sin(a), -math.cos(a))
    add = lambda P, v, k: (P[0] + k * v[0], P[1] + k * v[1])  # noqa: E731
    s = p.plate_thickness + p.clearance
    p0 = (p.front_wall, p.base_t + s * math.cos(a))
    p1 = add(p0, n, s)
    H = p0[1] + p.lip_depth * u[1]
    ft = add(p0, u, p.lip_depth)
    bt = add(p1, u, (H - p1[1]) / u[1])  # sporets bakvegg i toppen
    Dg = bt[0] + p.ridge_t / math.sin(a)  # dybde på sporblokken
    top_front = add(p1, u, p.support_len)
    top_back = add(top_front, n, p.support_t)
    arch_c = p.support_len - p.support_w / 2  # senter for buen (langs flisen)
    hole_r = p.support_w / 2 - p.hole_rim
    # Dråpeform: spissen ligger r*sqrt(2) over senteret. Flytt hullet ned så kanten øverst beholder hole_rim.
    drop = max(0.0, hole_r * math.sqrt(2) + p.hole_rim - p.support_w / 2) if p.teardrop else 0.0
    hole_c = arch_c - drop
    # ribben går opp til like under hullet; uten hull til midt på støtten
    fin_u = hole_c - hole_r - 3 if p.hole else 0.5 * p.support_len
    pb = add(p1, n, p.support_t)
    fin_a = add(pb, u, fin_u)
    fin_b = add(pb, u, p.support_t * math.cos(a) / math.sin(a))  # bakflaten møter bunnplaten
    com = add(add(p0, n, s / 2), u, p.plate_size / 2)
    D = max(top_back[0], com[0]) + p.base_extra
    fin_c = (min(fin_a[0] + 0.9 * (fin_a[1] - p.base_t), D - p.foot / 2), p.base_t)
    return dict(a=a, u=u, n=n, s=s, p0=p0, p1=p1, H=H, ft=ft, bt=bt, Dg=Dg, D=D, com=com,
                arch_c=arch_c, hole_r=hole_r, hole_c=hole_c, fin=(fin_a, fin_b, fin_c), fin_u=fin_u,
                zmax=p1[1] + p.support_len * u[1])


def check(p: Params) -> list[str]:
    e = []
    mw = min_wall(p.nozzle, p.wall_lines)
    if not 50 <= p.angle <= 85:
        e.append(f"angle {p.angle} utenfor 50-85")
    for name in ("base_t", "front_wall", "ridge_t", "support_t", "fin_t"):
        if getattr(p, name) < mw:
            e.append(f"{name} {getattr(p, name)} < min vegg {mw}")
    if min(p.plate_size, p.plate_thickness, p.width, p.lip_depth) <= 0 or p.clearance < 0:
        e.append("mål må være positive")
    if e:
        return e
    g = _geom(p)
    if p.support_w > p.width:
        e.append("støtten kan ikke være bredere enn foten")
    if p.hole and (p.hole_rim < 2 * mw or g["hole_r"] < 5):
        e.append("hole_rim for liten, eller støtten for smal til et hull")
    if p.hole and p.teardrop and _hole_overhang(p) > 50:
        e.append("hullet får for mye overheng selv med dråpeform: reduser angle")
    if g["fin_u"] < 10:
        e.append("støtten er for lav til ribbe under hullet: øk support_len eller hole_rim")
    if p.support_len > 0.8 * p.plate_size or p.support_len < 3 * p.lip_depth:
        e.append("support_len bør være mellom 3 x lip_depth og 0,8 x flisens høyde")
    if not (p.fin_t + 2 * mw <= p.waist < p.width - 2 * mw):
        e.append(f"waist må være mellom {p.fin_t + 2 * mw:.0f} og {p.width - 2 * mw:.0f}")
    if p.front_bar < g["Dg"] + 1:
        e.append(f"front_bar må være minst {g['Dg'] + 1:.0f} (sporet må stå på den brede delen)")
    if g["D"] - p.foot - p.front_bar < 15:
        e.append("for lite plass til midjen: øk base_extra eller reduser front_bar/foot")
    if not 0 <= p.round <= min(p.foot, p.front_bar) / 2:
        e.append("round for stor")
    if not 0 <= p.lead_in <= p.front_wall / 2:
        e.append("lead_in for stor")
    if not 0 <= p.edge_round <= min(p.front_wall - p.lead_in - 0.5, p.ridge_t - 0.5, (g["H"] - p.base_t) / 2):
        e.append(f"edge_round må være 0-{max(min(p.front_wall - p.lead_in, p.ridge_t) - 0.5, 0):.1f}")
    back, front = tip_angles(*g["com"], g["D"])
    side = math.degrees(math.atan2(p.width / 2, g["com"][1]))
    if min(back, front, side) < MIN_TIP_DEG:
        e.append(f"ustabil: tåler bare {min(back, front, side):.0f}° vipping: øk base_extra eller width")
    return e


def _base(p: Params, g: dict) -> cq.Shape:
    W, D = p.width, g["D"]
    plate = cq.Workplane("XY").box(W, D, p.base_t, centered=False)
    if p.round > 0:
        plate = plate.edges("|Z").fillet(p.round)
    L = D - p.front_bar - p.foot  # lengden på midjen
    inset = (W - p.waist) / 2
    R = (L * L / 4 + inset * inset) / (2 * inset)
    yc = p.front_bar + L / 2
    for xc in (inset - R, W - inset + R):
        plate = plate.cut(cq.Workplane("XY").workplane(offset=-1).center(xc, yc).circle(R).extrude(p.base_t + 2))
    if p.round > 0:  # myke overganger der buene møter sidene
        for x in (0, W):
            for y in (p.front_bar, D - p.foot):
                sel = cq.selectors.NearestToPointSelector((x, y, p.base_t / 2))
                plate = plate.edges("|Z").edges(sel).fillet(min(p.round, 4))
    return plate.val()


def _groove(p: Params, g: dict) -> cq.Shape:
    wp = cq.Workplane("XY").box(p.width, g["Dg"], g["H"], centered=False)
    if p.round > 0:  # hjørnene foran følger bunnplatens avrunding
        for x in (0, p.width):
            wp = cq.Workplane().add(wp.edges("|Z").edges(cq.selectors.NearestToPointSelector((x, 0, g["H"] / 2)))
                                    .fillet(p.round).val())
    if p.edge_round > 0:
        wp = wp.faces(">Z").edges().fillet(p.edge_round)
    block = wp.val()
    big = (g["H"] - p.base_t) / g["u"][1] + g["s"] + 5
    slot = cq.Solid.makeBox(p.width + 2, g["s"], big, pnt=cq.Vector(-1, 0, 0))
    slot = slot.rotate(cq.Vector(0, 0, 0), cq.Vector(1, 0, 0), -(90 - p.angle)).translate(cq.Vector(0, *g["p0"]))
    block = block.cut(slot)
    if p.lead_in > 0:
        c, (y, z), u = p.lead_in, g["ft"], g["u"]
        tri = [(y, z), (y - c, z), (y - c * u[0], z - c * u[1])]
        block = block.cut(cq.Workplane("YZ").workplane(offset=-1).polyline(tri).close().extrude(p.width + 2).val())
    return block


def _support(p: Params, g: dict) -> cq.Shape:
    w, ac, hc, r = p.support_w, g["arch_c"], g["hole_c"], g["hole_r"]
    arch = (cq.Workplane("XZ").center(0, ac / 2).rect(w, ac).extrude(-p.support_t)
            .union(cq.Workplane("XZ").center(0, ac).circle(w / 2).extrude(-p.support_t)))
    if not p.hole:
        return _place(p, g, arch)
    hole = cq.Workplane("XZ").workplane(offset=1).center(0, hc).circle(r).extrude(-p.support_t - 2)
    if p.teardrop:  # trekant med 90° spiss, tangent til sirkelen ved +-45°
        k = r / math.sqrt(2)
        tri = [(-k, hc + k), (0, hc + r * math.sqrt(2)), (k, hc + k), (0, hc)]
        hole = hole.union(cq.Workplane("XZ").workplane(offset=1).polyline(tri).close().extrude(-p.support_t - 2))
    return _place(p, g, arch.cut(hole))


def _place(p: Params, g: dict, arch) -> cq.Shape:
    arch = arch.val().translate(cq.Vector(p.width / 2, 0, 0))
    arch = arch.rotate(cq.Vector(0, 0, 0), cq.Vector(1, 0, 0), -(90 - p.angle))
    return arch.translate(cq.Vector(0, *g["p1"]))


def _fin(p: Params, g: dict) -> cq.Shape:
    a, b, c = g["fin"]
    return (cq.Workplane("YZ").workplane(offset=p.width / 2 - p.fin_t / 2)
            .polyline([b, a, c]).close().extrude(p.fin_t).val())


def build(p: Params) -> cq.Shape:
    g = _geom(p)
    solid = _base(p, g).fuse(_groove(p, g)).fuse(_support(p, g)).fuse(_fin(p, g))
    # Bunnen skal være helt plan: kutt alt som stikker under z = 0
    below = cq.Solid.makeBox(p.width + 20, g["D"] + 20, 20, pnt=cq.Vector(-10, -10, -20))
    return solid.cut(below).clean()


def expected_bbox(p: Params):
    g = _geom(p)
    return (p.width, g["D"], g["zmax"])


def expected_volume(p: Params):
    return None  # buede former: kontrolleres med gyldighet, vanntetthet og ytre mål


def info(p: Params) -> dict:
    g = _geom(p)
    tilt = play_tilt(p.plate_thickness, g["s"], p.support_len)
    back = tip_angles(*g["com"], g["D"])[0]
    side = math.degrees(math.atan2(p.width / 2, g["com"][1]))
    return {"Sporbredde": f"{g['s']:.2f} mm", "Flisen hviler i": f"ca. {p.angle - tilt:.1f}°",
            "Tåler vipping bakover": f"{back:.0f}° før den velter", "Tåler vipping sideveis": f"{side:.0f}°",
            "Hull i støtten": (f"Ø {2 * g['hole_r']:.0f} mm" + (", dråpeform" if p.teardrop else "")) if p.hole else "ingen",
            **({"Største overheng i hullet": f"ca. {_hole_overhang(p):.0f}° fra loddrett"} if p.hole else {})}


def _hole_overhang(p: Params) -> float:
    """Overheng øverst i hullet. Hullveggen står vinkelrett på støtten, som heller (90 - angle) grader."""
    sin_a = math.sin(math.radians(p.angle))
    # rund topp: veggen vender rett ned langs støtten; dråpe: 45° i støttens plan
    nz = sin_a * (math.cos(math.radians(45)) if p.teardrop else 1.0)
    return math.degrees(math.asin(nz))
