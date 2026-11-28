"""Veggoppheng: plate med nøkkelhull for skruer i veggen, og valgfrie kroker foran.

Platen henges på skruer som står litt ut av veggen. Skruehodet går inn i det store hullet,
og platen skyves ned så skruen glir opp i sporet. Lommen på baksiden gir plass til hodet.
Krokene har en 45°-kant i enden, så ting ikke glir av og alt printes uten support.
Printes med baksiden (mot veggen) ned på printeplaten.

Koordinater: X = bredde, Y = høyde (opp når den henger), Z = ut fra veggen.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import cadquery as cq

from cadlib.rules import min_wall

VIEWS = ("iso", "front")
TITLE = "Veggoppheng"
LABELS = {
    "width": "Bredde", "height": "Høyde", "thickness": "Tykkelse", "corner_r": "Hjørneradius",
    "keyholes": "Antall nøkkelhull", "screw_head_d": "Skruehode, diameter",
    "screw_shank_d": "Skrue, diameter (gjenger)", "screw_head_h": "Skruehode, høyde",
    "keyhole_clearance": "Klaring rundt skruen", "slot_len": "Lengde på nøkkelhullsspor",
    "top_margin": "Avstand fra toppkant", "hooks": "Antall kroker", "hook_w": "Krok, bredde",
    "hook_len": "Krok, lengde ut fra platen", "hook_t": "Krok, tykkelse", "hook_lip": "Krok, kant i enden",
    "hook_y": "Krok, høyde fra nederkant", "nozzle": "Dysediameter", "wall_lines": "Perimeterlinjer (min. vegg)",
}
ADVANCED = {"keyhole_clearance", "slot_len", "top_margin", "corner_r", "screw_head_h"}


@dataclass
class Params:
    width: float = 60.0
    height: float = 80.0
    thickness: float = 6.0
    corner_r: float = 4.0
    keyholes: int = 2
    screw_head_d: float = 8.0  # mål skruehodet; 4 mm treskrue har typisk ca. 8 mm hode
    screw_shank_d: float = 4.0  # mål skruen
    screw_head_h: float = 3.0  # hvor mye av hodet som skal inn i lommen; mål skruehodet
    keyhole_clearance: float = 0.6  # luft rundt hode og skrue
    slot_len: float = 10.0  # fra senter av det store hullet til enden av sporet
    top_margin: float = 12.0  # fra toppkant til enden av sporet
    hooks: int = 1
    hook_w: float = 10.0
    hook_len: float = 25.0
    hook_t: float = 6.0
    hook_lip: float = 6.0
    hook_y: float = 15.0  # fra nederkant til undersiden av kroken
    nozzle: float = 0.4
    wall_lines: int = 3


def _kh(p: Params) -> dict:
    Rh = (p.screw_head_d + p.keyhole_clearance) / 2
    ws = p.screw_shank_d + p.keyhole_clearance
    ye = p.height - p.top_margin
    yh = ye - p.slot_len
    dp = p.screw_head_h + p.keyhole_clearance
    xs = [p.width * (i + 1) / (p.keyholes + 1) for i in range(p.keyholes)]
    hx = [p.width * (i + 1) / (p.hooks + 1) for i in range(p.hooks)]
    return dict(Rh=Rh, ws=ws, ye=ye, yh=yh, dp=dp, xs=xs, hx=hx)


def check(p: Params) -> list[str]:
    e = []
    mw = min_wall(p.nozzle, p.wall_lines)
    k = _kh(p)
    if p.keyholes < 0 or p.hooks < 0:
        e.append("antall kan ikke være negativt")
    if p.screw_shank_d >= p.screw_head_d:
        e.append("skruehodet må være større enn skruen")
    if p.thickness < k["dp"] + mw:
        e.append(f"thickness {p.thickness} må være minst lomme {k['dp']:.1f} + min vegg {mw}")
    if p.keyholes:
        if p.top_margin < k["Rh"] + mw:
            e.append(f"top_margin må være minst {k['Rh'] + mw:.1f}")
        if p.slot_len < k["Rh"] + 1:
            e.append(f"slot_len må være minst {k['Rh'] + 1:.1f} så hodet holdes fast")
        if k["yh"] - k["Rh"] < mw:
            e.append("platen er for lav for nøkkelhullene")
        if p.width / (p.keyholes + 1) < 2 * k["Rh"] + mw:
            e.append("for mange nøkkelhull for bredden")
    if p.hooks:
        if p.hook_lip > p.hook_len - 1 or p.hook_lip < 0:
            e.append("hook_lip må være mindre enn hook_len")
        if min(p.hook_t, p.hook_w) < 2 * mw:
            e.append(f"krok tynnere enn {2 * mw}")
        if p.hook_y < 0 or p.hook_y + p.hook_t + p.hook_lip > p.height:
            e.append("kroken går utenfor platen")
        if p.keyholes and p.hook_y + p.hook_t > k["yh"] - k["Rh"] - 1:
            e.append("kroken overlapper nøkkelhullene: senk hook_y eller øk height")
        if p.width / (p.hooks + 1) < p.hook_w / 2 + 1 or (p.hooks > 1 and p.width / (p.hooks + 1) < p.hook_w + 1):
            e.append("for mange eller for brede kroker for bredden")
    if not 0 <= p.corner_r < min(p.width, p.height) / 2:
        e.append("corner_r utenfor gyldig område")
    return e


def build(p: Params) -> cq.Shape:
    k = _kh(p)
    t = p.thickness
    plate = cq.Workplane("XY").box(p.width, p.height, t, centered=False)
    if p.corner_r > 0:
        plate = plate.edges("|Z").fillet(p.corner_r)
    solid = plate.val()
    for x in k["xs"]:
        mid = (k["yh"] + k["ye"]) / 2
        base = cq.Workplane("XY").workplane(offset=-1)
        through = (base.center(x, k["yh"]).circle(k["Rh"]).extrude(t + 2)
                   .union(base.center(x, mid).rect(k["ws"], p.slot_len).extrude(t + 2))
                   .union(base.center(x, k["ye"]).circle(k["ws"] / 2).extrude(t + 2)))
        pocket = base.center(x, mid).slot2D(p.slot_len + 2 * k["Rh"], 2 * k["Rh"], angle=90).extrude(k["dp"] + 1)
        solid = solid.cut(through.union(pocket).val())
    for x in k["hx"]:
        y0, L, ht, lip = p.hook_y, p.hook_len, p.hook_t, p.hook_lip
        prof = [(y0, t), (y0, t + L), (y0 + ht + lip, t + L), (y0 + ht, t + L - lip), (y0 + ht, t)]
        hook = cq.Workplane("YZ").workplane(offset=x - p.hook_w / 2).polyline(prof).close().extrude(p.hook_w)
        solid = solid.fuse(hook.val())
    return solid.clean()


def expected_bbox(p: Params):
    return (p.width, p.height, p.thickness + (p.hook_len if p.hooks else 0))


def expected_volume(p: Params) -> float:
    k = _kh(p)
    t, Rh, a, L = p.thickness, k["Rh"], k["ws"] / 2, p.slot_len
    v = (p.width * p.height - (4 - math.pi) * p.corner_r**2) * t
    overlap = a * math.sqrt(Rh * Rh - a * a) + Rh * Rh * math.asin(a / Rh)
    through = math.pi * Rh**2 + 2 * a * L - overlap + math.pi * a * a / 2
    stadium = math.pi * Rh**2 + 2 * Rh * L
    v -= p.keyholes * (stadium * k["dp"] + through * (t - k["dp"]))
    v += p.hooks * p.hook_w * (p.hook_t * p.hook_len + p.hook_lip**2 / 2)
    return v


def info(p: Params) -> dict:
    k = _kh(p)
    return {"Hull for skruehode": f"{2 * k['Rh']:.1f} mm", "Spor for skrue": f"{k['ws']:.1f} mm",
            "Lomme bak": f"{k['dp']:.1f} mm dyp",
            "Skruene i veggen": f"{p.keyholes} stk, {k['xs'][1] - k['xs'][0]:.1f} mm mellom" if p.keyholes > 1
            else f"{p.keyholes} stk"}
