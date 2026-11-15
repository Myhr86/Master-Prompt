#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
KORTHOLDER – parametrisk hovedmodell (CadQuery / OpenCascade + Shapely)
=======================================================================

Én kilde til sannhet for hele produktet. Scriptet genererer:

  * STL + STEP for venstre/høyre endestykke (3D-print)
  * STL for testramme og klaringstest (3D-print)
  * STEP for hele sammenstillingen (tre + plast)
  * SVG-filer for LightBurn (skjæring rød, gravering blå), kerf-kompensert
  * Testfil for laser (kerf, tykkelsesmåler, korte testpaneler)
  * Konstruksjonskontroll (kollisjon, klaring, veggtykkelse, stabilitet,
    synlighet, kapasitet) -> qc_rapport.json + qc_rapport.md
  * Måltegninger (PNG/SVG) og scenedata for rendering (scene.json + STL)

Bruk:
    python3 kortholder.py                       # standard (6.00 mm kryssfiner)
    python3 kortholder.py --tykkelse 5.75       # målt platetykkelse
    python3 kortholder.py --tykkelse 5.8 --kerf 0.18 --klaring 0.20 --ut ../VARIANT

Koordinatsystem (sammenstilling):
    x = lengde (0 … 250, venstre -> høyre)
    y = dybde  (0 = fremkant, positiv bakover)
    z = høyde  (0 = bordflate)

Tverrsnittet er bygget i et rotert hjelpesystem (w, u):
    u = "opp langs kortet" (vippet THETA bakover fra loddrett)
    w = normalen ut mot spilleren
Alle trepaneler er rektangler som står 90° på hverandre i (w, u). Derfor er
alle tre-mot-tre-skjøter rette 90° buttskjøter, og alle vinkler ligger i det
3D-printede endestykket.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from dataclasses import dataclass, asdict, field

import numpy as np
from shapely.geometry import Polygon, MultiPolygon, Point, box, LineString
from shapely.ops import unary_union
from shapely import affinity
from shapely.ops import polylabel


# ----------------------------------------------------------------------------
# 1. PARAMETRE
# ----------------------------------------------------------------------------
@dataclass
class P:
    # --- materiale / maskin -------------------------------------------------
    T: float = 6.00           # MÅLT tykkelse kryssfiner [mm]  (viktigste parameter!)
    KERF: float = 0.15        # full skjærebredde laser [mm] (måles med testfil)
    CLR: float = 0.20         # klaring per side i lomme i endestykket [mm]

    # --- hovedmål ------------------------------------------------------------
    L: float = 250.0          # total lengde [mm]
    THETA: float = 20.0       # kortvinkel bakover fra loddrett [grader]

    # --- kort ----------------------------------------------------------------
    CARD_W: float = 63.0
    CARD_H: float = 88.0
    CARD_T: float = 0.30      # tykkelse per kort (papir 0.28-0.31, plast 0.31)
    N_ROW: int = 13           # kort per rad (2 rader)
    END_GAP: float = 1.5      # luft mellom ytterste kort og endestykke

    # --- tverrsnitt (alle i rotert system w/u) -----------------------------
    C1: float = 8.0           # kanalbredde fremre rad (bak front-lepp)
    LIP1: float = 16.0        # frontleppens høyde over hylle 1 (mer synlig tre)
    DU: float = 42.0          # nivåforskjell mellom radene langs kortet
    LIP2: float = 6.0         # midtpanelets høyde over hylle 2
    D: float = 50.0           # avstand fremre ryggstø -> bakre ryggstø (forside-forside)
    H2: float = 52.0          # bakre ryggstø over hylle 2
    Z_CLEAR: float = 5.5      # min. avstand tre -> bord (endestykkene bærer)
    ROD_D: float = 10.0       # skjult stålstang (vekt/avstiving), 0 = ingen
    ROD_HOLE_CLR: float = 0.25  # klaring per side i stanghullet
    ROD_HOLE_DEPTH: float = 8.0
    RHO_STEEL: float = 7.85e-3

    # --- endestykke ---------------------------------------------------------
    M: float = 5.0            # materialtykkelse rundt treverket i profilet
    T_CAP: float = 14.0       # total tykkelse endestykke (x)
    POCKET: float = 8.0       # dybde lomme (innstikk av tre)
    R_PROFILE: float = 4.0    # avrunding av profilets hjørner
    R_EDGE: float = 2.0       # avrunding av ytterflatens kant (3D)
    CH_INNER: float = 0.6     # fas på innerflatens kant (mot elefantfot)
    CH_POCKET: float = 0.5    # innføringsfas i lommeåpning
    RELIEF_R: float = 0.7     # hjørneavlastning (dogbone) i lomme
    SPADE_H: float = 40.0     # maks høyde sparsymbol
    SPADE_DEPTH: float = 1.0  # dybde senket sparsymbol
    FOOT_D: float = 8.4       # lomme for silikonføtter Ø8 (0 = ingen)
    FOOT_DEPTH: float = 1.0

    # --- laser layout ---------------------------------------------------------
    SHEET: float = 400.0
    SHEET_MARGIN: float = 5.0
    PART_GAP: float = 4.0

    # --- materialdata (stabilitet) ----------------------------------------
    RHO_PLY: float = 0.68e-3  # g/mm3 bjørk kryssfiner
    RHO_CAP: float = 1.27e-3 * 0.62  # PETG * effektiv fylling (4 vegger, 30% gyroid)
    CARD_MASS: float = 1.8    # g per kort

    @property
    def th(self):
        return math.radians(self.THETA)


# ----------------------------------------------------------------------------
# 2. TVERRSNITT
# ----------------------------------------------------------------------------
class Section:
    """Trepanelenes tverrsnitt. Rektangler i (w,u) -> verden (y,z)."""

    def __init__(self, p: P):
        self.p = p
        t, th = p.T, p.th
        s, c = math.sin(th), math.cos(th)
        # høyde på hjørnet hylle1/ryggstø1 slik at laveste trepunkt = Z_CLEAR
        self.z1 = p.Z_CLEAR + t * (c + s)
        # frontpanelets bunn (bakre nedre hjørne på Z_CLEAR)
        uFb = (p.Z_CLEAR - self.z1 - p.C1 * s) / c
        # bakre ryggstøs bunn (bakre nedre hjørne på Z_CLEAR)
        uR2b = (p.Z_CLEAR - self.z1 + (p.D + t) * s) / c
        self.panels_wu = {
            # navn: (w0, w1, u0, u1)
            "F":  (p.C1, p.C1 + t, uFb, p.LIP1),
            "S1": (0.0, p.C1, -t, 0.0),
            "R1": (-t, 0.0, -t, p.DU + p.LIP2),
            "S2": (-p.D, -t, p.DU - t, p.DU),
            "R2": (-p.D - t, -p.D, uR2b, p.DU + p.H2),
        }
        self.y1 = 0.0  # justeres slik at endestykkets front = y 0
        self.desc = {
            "F":  "Frontpanel / front-lepp",
            "S1": "Hylle 1 (fremre rad)",
            "R1": "Ryggstø 1 / midtpanel",
            "S2": "Hylle 2 (bakre rad)",
            "R2": "Ryggstø 2 / bakpanel",
        }
        # midlertidig y1=0, beregn endestykke, flytt så fronten havner på y=0
        prof = self.cap_profile_rounded()
        self.y1 = -prof.bounds[0]

    # (w,u) -> (y,z)
    def W(self, w, u):
        s, c = math.sin(self.p.th), math.cos(self.p.th)
        return (self.y1 + u * s - w * c, self.z1 + u * c + w * s)

    def panel_width(self, n):
        w0, w1, u0, u1 = self.panels_wu[n]
        # bredde i laserplanet (den dimensjonen som ikke er tykkelsen)
        return (u1 - u0) if n in ("F", "R1", "R2") else (w1 - w0)

    def panel_poly(self, n):
        w0, w1, u0, u1 = self.panels_wu[n]
        return Polygon([self.W(w0, u0), self.W(w1, u0), self.W(w1, u1), self.W(w0, u1)])

    def union_wu(self):
        return unary_union([box(w0, u0, w1, u1) for (w0, w1, u0, u1) in self.panels_wu.values()])

    def union(self):
        """Eksakt union i (w,u) og så rotert -> ingen numeriske glipper."""
        U = self.union_wu()
        s, c = math.sin(self.p.th), math.cos(self.p.th)
        # y = y1 - c*w + s*u ; z = z1 + s*w + c*u
        return affinity.affine_transform(U, [-c, s, s, c, self.y1, self.z1])

    def cap_profile(self):
        p = self.p
        sec = self.union()
        parts = [sec.buffer(p.M, join_style=2, mitre_limit=5.0)]
        for n in self.panels_wu:
            poly = self.panel_poly(n)
            pts = list(poly.exterior.coords)[:-1]
            proj = [(y, 0.0) for (y, z) in pts]
            parts.append(Polygon(pts + proj).convex_hull)
        prof = unary_union(parts)
        ymin, zmin, ymax, zmax = prof.bounds
        prof = prof.intersection(box(ymin - 10, 0.0, ymax + 10, zmax + 10))
        prof = prof.simplify(0.05)
        return prof

    def cap_profile_rounded(self):
        r = self.p.R_PROFILE
        pr = self.cap_profile()
        pr = pr.buffer(-r, quad_segs=16).buffer(2 * r, quad_segs=16).buffer(-r, quad_segs=16)
        if isinstance(pr, MultiPolygon):
            pr = max(pr.geoms, key=lambda g: g.area)
        return pr

    def convex_wood_corners(self):
        """Ytre (konvekse) hjørner av tre-unionen -> trenger hjørneavlastning i lomma."""
        sec = self.union()
        pts = list(sec.exterior.coords)[:-1]
        out = []
        n = len(pts)
        # orientering
        area2 = sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n))
        ccw = area2 > 0
        for i in range(n):
            a, b, c_ = np.array(pts[i - 1]), np.array(pts[i]), np.array(pts[(i + 1) % n])
            d1, d2 = b - a, c_ - b
            cr = d1[0] * d2[1] - d1[1] * d2[0]
            if abs(cr) < 1e-9:
                continue
            if (cr > 0) == ccw:
                out.append(tuple(b))
        return out

    def rod_center(self):
        """Stang så lavt som mulig (3 mm gods under hullet) og rett bak R1 med
        STANG_LUFT mm luft til treverket. Analytisk – identisk regel i OpenSCAD."""
        p = self.p
        th = p.th
        sn, cs = math.sin(th), math.cos(th)
        rh = p.ROD_D / 2 + p.ROD_HOLE_CLR
        rr = p.ROD_D / 2 + 2.2                       # luft 2.2 mm til tre (gir ≥1.5 mm vegg mot lomma)
        z = rh + 3.0
        # tilfelle 1: avstand til R1 bakflate (w = -T)
        y_line = self.y1 + (sn * (z - self.z1) + p.T + rr) / cs
        u_line = sn * (y_line - self.y1) + cs * (z - self.z1)
        Ay, Az = self.W(-p.T, -p.T)
        if u_line >= -p.T:
            y = y_line
        else:
            y = Ay + math.sqrt(max(rr ** 2 - (z - Az) ** 2, 0.0))
        return (y, z)

    def pocket(self):
        p = self.p
        sec = self.union()
        pk = sec.buffer(p.CLR, join_style=2, mitre_limit=5.0)
        rel = [Point(c).buffer(p.RELIEF_R, quad_segs=8) for c in self.convex_wood_corners()]
        return unary_union([pk] + rel).simplify(0.01)


# ----------------------------------------------------------------------------
# 3. SPARSYMBOL
# ----------------------------------------------------------------------------
def spade_polygon(h=1.0):
    """Klassisk spar: invertert hjerte + stilk med konkave sider. Høyde h, bunn y=0."""
    t = np.linspace(0, 2 * np.pi, 400)
    x = 16 * np.sin(t) ** 3
    y = 13 * np.cos(t) - 5 * np.cos(2 * t) - 2 * np.cos(3 * t) - np.cos(4 * t)
    body = Polygon(np.c_[x, -y]).buffer(0)          # spiss opp
    # stilk
    bx0, by0, bx1, by1 = body.bounds
    stem_top = by0 + 6.0
    stem_bot = by0 - 9.0
    half_top, half_bot = 1.3, 7.0
    # konkave sider via bue-punkter
    k = np.linspace(0, 1, 30)
    left = [(-(half_top + (half_bot - half_top) * (kk ** 2.2)), stem_top - (stem_top - stem_bot) * kk) for kk in k]
    right = [(-xx, yy) for (xx, yy) in reversed(left)]
    stem = Polygon(left + right)
    sp = unary_union([body, stem]).buffer(0.3).buffer(-0.3)
    x0, y0, x1, y1 = sp.bounds
    sp = affinity.translate(sp, -(x0 + x1) / 2, -y0)
    sc = h / (y1 - y0)
    return affinity.scale(sp, sc, sc, origin=(0, 0))


def place_spade(profile: Polygon, p: P):
    """Største sparsymbol (≤ SPADE_H) som får plass med god margin på ytterflaten."""
    margin = p.R_EDGE + 4.0
    inner = profile.buffer(-margin)
    if isinstance(inner, MultiPolygon):
        inner = max(inner.geoms, key=lambda g: g.area)
    best = None
    c = polylabel(inner, tolerance=0.2)
    cands = [(c.x, c.y)]
    xs = np.linspace(inner.bounds[0], inner.bounds[2], 25)
    zs = np.linspace(inner.bounds[1], inner.bounds[3], 25)
    cands += [(a, b) for a in xs for b in zs if inner.contains(Point(a, b))]
    for (cy, cz) in cands:
        lo, hi = 5.0, p.SPADE_H
        if not inner.contains(affinity.translate(spade_polygon(lo), cy, cz - lo / 2)):
            continue
        for _ in range(25):
            mid = (lo + hi) / 2
            if inner.contains(affinity.translate(spade_polygon(mid), cy, cz - mid / 2)):
                lo = mid
            else:
                hi = mid
        if best is None or lo > best[0] + 0.3:
            best = (lo, cy, cz)
    h, cy, cz = best
    return affinity.translate(spade_polygon(h), cy, cz - h / 2), h


# ----------------------------------------------------------------------------
# 4. CAD (CadQuery)
# ----------------------------------------------------------------------------
def cq_poly(wp, poly: Polygon):
    pts = [tuple(map(float, c)) for c in list(poly.exterior.coords)[:-1]]
    return wp.polyline(pts).close()


def build_cap(sec: Section, p: P, log):
    import cadquery as cq
    prof_sharp = sec.cap_profile().simplify(0.3)
    pts = [tuple(map(float, c)) for c in list(prof_sharp.exterior.coords)[:-1]]
    # profil med ekte buer (Sketch-fillet) -> pent STEP + robust 3D-fillet
    body = None
    try:
        sk = cq.Sketch().polygon(pts + [pts[0]]).vertices().fillet(p.R_PROFILE)
        body = cq.Workplane("YZ").placeSketch(sk).extrude(p.T_CAP)
        log.append("Profil: ekte buer (Sketch-fillet R%.1f)" % p.R_PROFILE)
    except Exception as e:  # fallback: shapely-avrundet polylinje
        log.append("Profil: polylinje-fallback (%s)" % e)
        body = cq_poly(cq.Workplane("YZ"), sec.cap_profile_rounded()).extrude(p.T_CAP)
    # ytterflate (x=0) avrundes, innerflate (x=T_CAP) fases
    try:
        body = body.faces("<X").edges().fillet(p.R_EDGE)
        log.append("Ytterkant: fillet R%.1f OK" % p.R_EDGE)
    except Exception as e:
        log.append("Ytterkant: fillet feilet (%s) – forsøker fas" % e)
        try:
            body = body.faces("<X").edges().chamfer(p.R_EDGE * 0.7)
        except Exception as e2:
            log.append("Ytterkant: fas feilet (%s)" % e2)
    try:
        body = body.faces(">X").edges().chamfer(p.CH_INNER)
        log.append("Innerkant: fas %.1f OK" % p.CH_INNER)
    except Exception as e:
        log.append("Innerkant: fas feilet (%s)" % e)

    # lomme (blind) fra innerflaten
    pk = sec.pocket()
    pocket = cq_poly(cq.Workplane("YZ").workplane(offset=p.T_CAP - p.POCKET), pk).extrude(p.POCKET + 1)
    body = body.cut(pocket)
    # innføringsfas: koniske kanter i lommeåpningen
    # innføringsfas i lommeåpningen, laget som 2 trinn (= 45° fas i printoppløsning)
    for k_, (off, dep) in enumerate(((p.CH_POCKET, p.CH_POCKET / 2), (p.CH_POCKET / 2, p.CH_POCKET))):
        pk_out = pk.buffer(off, join_style=2, mitre_limit=5.0).simplify(0.01)
        st = cq_poly(cq.Workplane("YZ").workplane(offset=p.T_CAP - dep), pk_out).extrude(dep + 1)
        body = body.cut(st)
    log.append("Lommefas %.1f mm (2 trinn) OK" % p.CH_POCKET)
    # blindhull for skjult stålstang
    if p.ROD_D > 0:
        ry, rz = sec.rod_center()
        hole = (cq.Workplane("YZ").workplane(offset=p.T_CAP - p.ROD_HOLE_DEPTH).center(ry, rz)
                .circle(p.ROD_D / 2 + p.ROD_HOLE_CLR).extrude(p.ROD_HOLE_DEPTH + 1))
        body = body.cut(hole)
        log.append("Stanghull Ø%.2f x %.0f i (y=%.1f, z=%.1f)" % (p.ROD_D + 2 * p.ROD_HOLE_CLR, p.ROD_HOLE_DEPTH, ry, rz))

    # sparsymbol på ytterflaten (x=0)
    prof_r = sec.cap_profile_rounded()
    spade, sh = place_spade(prof_r, p)
    sp = cq_poly(cq.Workplane("YZ").workplane(offset=-0.01), spade).extrude(p.SPADE_DEPTH + 0.01)
    body = body.cut(sp)
    log.append("Sparsymbol: høyde %.1f mm, dybde %.1f mm" % (sh, p.SPADE_DEPTH))
    bx = spade.bounds
    sy, sz = (bx[0] + bx[2]) / 2, bx[1]
    sn, cs = math.sin(p.th), math.cos(p.th)
    dy, dz = sy - sec.y1, sz - sec.z1
    sec.spade_wu = (-cs * dy + sn * dz, sn * dy + cs * dz, sh)

    # lommer for silikonføtter i bunnen
    if p.FOOT_D > 0:
        ys = bottom_contact(prof_r)
        y0, y1 = ys
        sec.feet_rel = [y0 + 10.0 - sec.y1, y1 - 10.0 - sec.y1]
        for yy in (y0 + 10.0, y1 - 10.0):
            foot = (cq.Workplane("XY").workplane(offset=-0.01)
                    .center(p.T_CAP / 2, yy).circle(p.FOOT_D / 2).extrude(p.FOOT_DEPTH + 0.01))
            body = body.cut(foot)
    return body, spade, sh


def bottom_contact(prof: Polygon):
    line = LineString([(-1000, 0.05), (1000, 0.05)])
    seg = prof.intersection(line)
    return seg.bounds[0], seg.bounds[2]


def build_testframe(sec: Section, p: P):
    """Tynn ramme med eksakt samme lomme -> rask passformtest (≈1 t print)."""
    import cadquery as cq
    pk = sec.pocket()
    outer = pk.buffer(3.0, join_style=1).simplify(0.05)
    floor = 1.2
    depth = 6.0
    fr = cq_poly(cq.Workplane("YZ"), outer).extrude(floor + depth)
    cut = cq_poly(cq.Workplane("YZ").workplane(offset=floor), pk).extrude(depth + 1)
    return fr.cut(cut)


def build_clearance_coupon(p: P):
    """Klaringstest: 5 spor T+0.10 … T+0.50 (dobbel klaring 0.1-0.5). Prikker = trinn."""
    import cadquery as cq
    n = 5
    pitch = 16.0
    W = n * pitch + 6
    blk = cq.Workplane("XY").box(W, 24, 12, centered=(False, False, False))
    for i in range(n):
        wdt = p.T + 0.10 * (i + 1)
        x = 6 + i * pitch + (pitch - 6 - wdt) / 2
        slot = cq.Workplane("XY").workplane(offset=12 - 9).center(x + wdt / 2, 12).rect(wdt, 30).extrude(10)
        blk = blk.cut(slot)
        for k in range(i + 1):
            dot = (cq.Workplane("XZ").workplane(offset=0.01).center(x + wdt / 2 - (i) * 1.25 + k * 2.5, 3.0)
                   .circle(0.8).extrude(-0.6))
            blk = blk.cut(dot)
    return blk


# ----------------------------------------------------------------------------
# 5. KORTPLASSERING (fysisk modell av vifte-stablede kort)
# ----------------------------------------------------------------------------
def card_layout(p: P):
    inner0 = p.T_CAP + p.END_GAP
    inner1 = p.L - p.T_CAP - p.END_GAP
    pitch = (inner1 - inner0 - p.CARD_W) / (p.N_ROW - 1)
    xs = [inner0 + i * pitch for i in range(p.N_ROW)]
    # hver kort: w(x) = a + b*(x - x_i) (liten vridning) – hviler på kortene bak
    cards = []
    samples = 200
    for i, xi in enumerate(xs):
        X = np.linspace(xi, xi + p.CARD_W, samples)
        g = np.zeros_like(X)
        for (xj, a, b) in cards:
            m = (X >= xj) & (X <= xj + p.CARD_W)
            g[m] = np.maximum(g[m], a + b * (X[m] - xj) + p.CARD_T)
        best = None
        for bb in np.linspace(-0.06, 0.06, 1201):
            aa = np.max(g - bb * (X - xi))
            obj = aa + bb * p.CARD_W / 2  # lavest mulig midt (tyngdekraft mot ryggstø)
            if best is None or obj < best[0] - 1e-12:
                best = (obj, aa, bb)
        cards.append((xi, best[1], best[2]))
    return pitch, cards


# ----------------------------------------------------------------------------
# 6. SVG / LIGHTBURN
# ----------------------------------------------------------------------------
CUT = "#FF0000"     # LightBurn lag 02 (rød)  -> SKJÆR
ENG = "#0000FF"     # LightBurn lag 01 (blå)  -> GRAVER (fill)
GUIDE = "#00E000"   # LightBurn lag 03 (grønn)-> kun info, sett Output = av


def text_paths(txt, x, y, size, anchor="left"):
    """Tekst -> lukkede SVG-stier (ingen fontavhengighet i LightBurn)."""
    from matplotlib.textpath import TextPath
    from matplotlib.font_manager import FontProperties
    tp = TextPath((0, 0), txt, size=size, prop=FontProperties(family="DejaVu Sans", weight="bold"))
    polys = tp.to_polygons(closed_only=True)
    ext = tp.get_extents()
    dx = {"left": 0, "center": -ext.width / 2, "right": -ext.width}[anchor] - ext.x0
    d = ""
    for poly in polys:
        pts = [(x + px + dx, y - py) for (px, py) in poly]
        d += "M" + " L".join("%.3f,%.3f" % q for q in pts) + " Z "
    return d


def rect_path(x, y, w, h, grow):
    x -= grow; y -= grow; w += 2 * grow; h += 2 * grow
    return "M%.3f,%.3f H%.3f V%.3f H%.3f Z" % (x, y, x + w, y + h, x)


def poly_path(poly: Polygon, ox, oy, flipy=False):
    pts = list(poly.exterior.coords)[:-1]
    s = -1 if flipy else 1
    return "M" + " L".join("%.3f,%.3f" % (ox + a, oy + s * b) for (a, b) in pts) + " Z"


class SVG:
    def __init__(self, w, h, title):
        self.w, self.h, self.title = w, h, title
        self.items = []

    def path(self, d, color, fill=False):
        if fill:
            self.items.append('<path d="%s" fill="%s" stroke="%s" stroke-width="0.05"/>' % (d, color, color))
        else:
            self.items.append('<path d="%s" fill="none" stroke="%s" stroke-width="0.1"/>' % (d, color))

    def save(self, fn):
        with open(fn, "w") as f:
            f.write('<?xml version="1.0" encoding="UTF-8"?>\n')
            f.write('<svg xmlns="http://www.w3.org/2000/svg" width="%.3fmm" height="%.3fmm" '
                    'viewBox="0 0 %.3f %.3f">\n<title>%s</title>\n' % (self.w, self.h, self.w, self.h, self.title))
            for it in self.items:
                f.write(it + "\n")
            f.write("</svg>\n")


def layout_parts(sec: Section, p: P, LW):
    parts = [(n, sec.panel_width(n)) for n in ("R2", "R1", "S2", "F", "S1")]
    return parts


def engrave_spade_F(sec, p, LW, ox, oy, wF):
    sp = spade_polygon(min(14.0, wF * 0.55))
    b = sp.bounds
    cx, cy = ox + LW / 2, oy + wF / 2
    # SVG y nedover -> speil y slik at spissen peker mot panelets topp (u1 = LIP1)
    # Panelet legges med u1 (toppkant) øverst i SVG => spiss opp = negativ svg-y
    return poly_path(sp, cx, cy + (b[3] - b[1]) / 2, flipy=True)


def engrave_spade_R2(sec, p, LW, ox, oy, wR):
    h = min(22.0, wR * 0.3)
    sp = spade_polygon(h)
    cx = ox + LW / 2
    # plasseres i øvre del av bakpanelet (synlig for motspillere), spiss mot toppkant
    cy = oy + 10 + h
    return poly_path(sp, cx, cy, flipy=True)


def make_svgs(sec: Section, p: P, outdir, LW):
    g = p.KERF / 2
    parts = layout_parts(sec, p, LW)
    files = {}

    def draw_set(svg, ox, oy, engrave=True, rotated=None):
        y = oy
        placed = {}
        for n, wdt in parts:
            if rotated and n in rotated:
                continue
            svg.path(rect_path(ox, y, LW, wdt, g), CUT)
            if engrave and n == "F":
                svg.path(engrave_spade_F(sec, p, LW, ox, y, wdt), ENG, fill=True)
            if engrave and n == "R2":
                svg.path(engrave_spade_R2(sec, p, LW, ox, y, wdt), ENG, fill=True)
            placed[n] = (ox, y)
            y += wdt + p.PART_GAP + p.KERF
        return y, placed

    # --- 1 sett ---
    total_h = sum(w for _, w in parts) + (len(parts) - 1) * (p.PART_GAP + p.KERF) + 2 * p.SHEET_MARGIN
    W1 = LW + 2 * p.SHEET_MARGIN
    for eng, name in ((True, "kortholder_1sett.svg"), (False, "kortholder_1sett_KUN_SKJAERING.svg")):
        s = SVG(W1, total_h, "Kortholder 1 sett T=%.2f kerf=%.2f" % (p.T, p.KERF))
        draw_set(s, p.SHEET_MARGIN, p.SHEET_MARGIN, engrave=eng)
        s.save(os.path.join(outdir, name))
        files[name] = (W1, total_h)

    # --- 2 sett på 400x400 ---
    s = SVG(p.SHEET, p.SHEET, "Kortholder 2 sett 400x400 T=%.2f" % p.T)
    y, _ = draw_set(s, p.SHEET_MARGIN, p.SHEET_MARGIN, engrave=True)
    # sett 2: S2, F, S1 under sett 1; R2 og R1 roteres 90° i høyre kolonne
    rot = {"R2", "R1"}
    y2 = y
    for n, wdt in parts:
        if n in rot:
            continue
        s.path(rect_path(p.SHEET_MARGIN, y2, LW, wdt, g), CUT)
        if n == "F":
            s.path(engrave_spade_F(sec, p, LW, p.SHEET_MARGIN, y2, wdt), ENG, fill=True)
        y2 += wdt + p.PART_GAP + p.KERF
    xcol = p.SHEET_MARGIN + LW + p.PART_GAP + p.KERF
    for n in ("R2", "R1"):
        wdt = sec.panel_width(n)
        s.path(rect_path(xcol, p.SHEET_MARGIN, wdt, LW, g), CUT)
        if n == "R2":
            h = min(22.0, wdt * 0.3)
            sp = affinity.rotate(spade_polygon(h), 90, origin=(0, 0))  # spiss mot høyre = toppkant
            bb = sp.bounds
            cx = xcol + wdt - 10 - (bb[2])
            s.path(poly_path(sp, cx, p.SHEET_MARGIN + LW / 2, flipy=True), ENG, fill=True)
        xcol += wdt + p.PART_GAP + p.KERF
    fit = {"x_max": xcol - p.PART_GAP - p.KERF + g, "y_max": y2 - p.PART_GAP - p.KERF + g}
    s.save(os.path.join(outdir, "kortholder_2sett_400x400.svg"))
    files["kortholder_2sett_400x400.svg"] = (p.SHEET, p.SHEET, fit)

    # --- separate deler med gravering (F og R2) ---
    wF, wR = sec.panel_width("F"), sec.panel_width("R2")
    hh = 2 * p.SHEET_MARGIN + wF + wR + p.PART_GAP + p.KERF
    s = SVG(W1, hh, "Paneler med gravering (F, R2)")
    s.path(rect_path(p.SHEET_MARGIN, p.SHEET_MARGIN, LW, wR, g), CUT)
    s.path(engrave_spade_R2(sec, p, LW, p.SHEET_MARGIN, p.SHEET_MARGIN, wR), ENG, fill=True)
    yF = p.SHEET_MARGIN + wR + p.PART_GAP + p.KERF
    s.path(rect_path(p.SHEET_MARGIN, yF, LW, wF, g), CUT)
    s.path(engrave_spade_F(sec, p, LW, p.SHEET_MARGIN, yF, wF), ENG, fill=True)
    s.save(os.path.join(outdir, "deler_med_gravering_F_R2.svg"))

    # --- testfil ---
    make_test_svg(sec, p, outdir)
    return files


def make_test_svg(sec: Section, p: P, outdir):
    g = p.KERF / 2
    W, H = 200.0, 175.0
    s = SVG(W, H, "Testfil kerf / tykkelse / passform")
    m = 5.0
    # 1) kerf-kvadrater 20.00 mm UTEN kompensasjon
    for i in range(3):
        x = m + i * 26
        s.path(rect_path(x, m, 20, 20, 0.0), CUT)
        s.path(text_paths("K%d" % (i + 1), x + 10, m + 13, 6, "center"), ENG, fill=True)
    s.path(text_paths("20.00 mm uten kerf-komp.", m + 80, m + 8, 3.2), ENG, fill=True)
    s.path(text_paths("kerf = 20.00 - malt", m + 80, m + 14, 3.2), ENG, fill=True)
    # 2) tykkelsesmåler (kam) med spor 5.4 … 6.6 (kerf-kompensert)
    y0 = m + 28
    widths = [round(5.4 + 0.1 * k, 2) for k in range(13)]
    pitch = 13.5
    comb_w = len(widths) * pitch + 6
    depth = 14.0
    hh = 34.0
    # kontur som én lukket sti (spor er åpne mot toppen)
    pts = [(m, y0)]
    for k, wd in enumerate(widths):
        cx = m + 6 + k * pitch + pitch / 2 - 3
        a, b = cx - wd / 2 + g, cx + wd / 2 - g
        pts += [(a, y0), (a, y0 + depth), (b, y0 + depth), (b, y0)]
    pts += [(m + comb_w, y0), (m + comb_w, y0 + hh), (m, y0 + hh)]
    d = "M" + " L".join("%.3f,%.3f" % q for q in pts) + " Z"
    # ytterkontur må også kompenseres: forskyv ut g (approks. – kun ytterkant)
    s.path(d, CUT)
    for k, wd in enumerate(widths):
        cx = m + 6 + k * pitch + pitch / 2 - 3
        s.path(text_paths("%.1f" % wd, cx, y0 + depth + 7, 3.0, "center"), ENG, fill=True)
    s.path(text_paths("Tykkelse: sporet som gir stramt glidepass = T", m + 3, y0 + hh - 3, 3.2), ENG, fill=True)
    # 3) korte testpaneler (40 mm) av alle fem panelene, kerf-kompensert
    y = y0 + hh + 6
    x = m
    for n in ("R2", "R1", "S2", "F", "S1"):
        wdt = sec.panel_width(n)
        if x + wdt > W - m:
            x = m
            y += 46
        s.path(rect_path(x, y, wdt, 40.0, g), CUT)
        s.path(text_paths(n, x + wdt / 2, y + 22, 5 if wdt > 12 else 3.0, "center"), ENG, fill=True)
        x += wdt + 5
    s.save(os.path.join(outdir, "test_kerf_tykkelse_passform.svg"))


# ----------------------------------------------------------------------------
# 7. KONSTRUKSJONSKONTROLL
# ----------------------------------------------------------------------------
def tri_of(shape, tol=0.02):
    import trimesh
    import cadquery as cq
    vs, fs = shape.val().tessellate(tol, 0.2) if hasattr(shape, "val") else shape.tessellate(tol, 0.2)
    return trimesh.Trimesh(np.array([(v.x, v.y, v.z) for v in vs]), np.array(fs), process=True)


def man(tm):
    import manifold3d as mf
    return mf.Manifold(mf.Mesh(vert_properties=np.asarray(tm.vertices, dtype=np.float32),
                               tri_verts=np.asarray(tm.faces, dtype=np.uint32)))


def inter_vol(a, b):
    r = (man(a) ^ man(b))
    return r.volume()


def card_mesh(p: P, sec: Section, row, xi, a, b):
    import trimesh
    th = p.th
    s, c = math.sin(th), math.cos(th)
    uofs = 0.0 if row == 0 else p.DU
    wofs = 0.0 if row == 0 else -p.D
    # lokal boks: x 0..W, u 0..H, w 0..T  -> vri om u-aksen (w endres langs x)
    bx = trimesh.creation.box(extents=(p.CARD_W, p.CARD_H, p.CARD_T))
    bx.apply_translation((p.CARD_W / 2, p.CARD_H / 2, p.CARD_T / 2))
    V = bx.vertices.copy()
    X = xi + V[:, 0]
    U = uofs + V[:, 1] + 0.02           # 0.02: hviler på hylla
    Wc = wofs + a + b * V[:, 0] + V[:, 2] + 0.01
    Y = sec.y1 + U * s - Wc * c
    Z = sec.z1 + U * c + Wc * s
    bx.vertices = np.c_[X, Y, Z]
    return bx


def visibility(p: P, sec: Section, front_stack_w, alpha_deg):
    """Synlig høyde (langs kortet) av bakre rads kort over fremre rads toppkant."""
    th = p.th
    a = math.radians(alpha_deg)
    d_eff = p.D + front_stack_w
    return p.DU + d_eff * math.tan(a - th)


def run_qc(sec, p, parts3d, caps, cards_tm, prof, LW, pitch, cards, log, rod_tm=None):
    qc = {"log": log}
    ok = True
    # 1) gyldige volum
    meshes = {}
    for n, tm in parts3d.items():
        meshes[n] = tm
    meshes["CAP_L"], meshes["CAP_R"] = caps
    if rod_tm is not None:
        meshes["STANG"] = rod_tm
    qc["meshes"] = {n: {"watertight": bool(tm.is_watertight), "volume_cm3": round(tm.volume / 1000, 2),
                        "bounds": np.round(tm.bounds, 2).tolist()} for n, tm in meshes.items()}
    for n, tm in meshes.items():
        ok &= tm.is_watertight
    # 2) kollisjon tre/plast/kort
    names = list(meshes.keys())
    inter = {}
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            v = inter_vol(meshes[names[i]], meshes[names[j]])
            if v > 0.5:
                inter["%s/%s" % (names[i], names[j])] = round(v, 3)
    qc["interference_mm3_parts"] = inter
    ok &= len(inter) == 0
    card_hits = {}
    for k, cm in enumerate(cards_tm):
        for n, tm in meshes.items():
            v = inter_vol(cm, tm)
            if v > 0.05:
                card_hits["kort%d/%s" % (k, n)] = round(v, 3)
    for r in range(2):
        for i in range(p.N_ROW - 1):
            for j in range(i + 1, min(i + 6, p.N_ROW)):
                v = inter_vol(cards_tm[r * p.N_ROW + i], cards_tm[r * p.N_ROW + j])
                if v > 0.05:
                    card_hits["rad%d kort%d/kort%d" % (r, i, j)] = round(v, 3)
    # rad mot rad
    for i in range(p.N_ROW):
        for j in range(p.N_ROW):
            v = inter_vol(cards_tm[i], cards_tm[p.N_ROW + j])
            if v > 0.05:
                card_hits["front%d/bak%d" % (i, j)] = round(v, 3)
    qc["interference_mm3_cards"] = card_hits
    ok &= len(card_hits) == 0
    # 3) klaring og vegg
    sec_u = sec.union()
    pk = sec.pocket()
    qc["pocket_contains_wood"] = bool(pk.contains(sec_u))
    # minste klaring = avstand fra tre-kontur til lomme-kontur (utenom hjørneavlastning)
    samp = [sec_u.exterior.interpolate(t, normalized=True) for t in np.linspace(0, 1, 4000)]
    dists = [pk.exterior.distance(pt) for pt in samp]
    qc["pocket_clearance_min_max"] = [round(min(dists), 3), round(max(dists), 3)]
    wall = [prof.exterior.distance(Point(c)) for c in pk.exterior.coords]
    qc["cap_wall_min_mm"] = round(min(wall), 2)
    ok &= qc["pocket_contains_wood"] and qc["cap_wall_min_mm"] >= 3.5
    if p.ROD_D > 0:
        ry, rz = sec.rod_center()
        rc = Point(ry, rz)
        qc["rod_center_yz"] = [round(ry, 2), round(rz, 2)]
        qc["rod_clearance_to_wood_mm"] = round(sec_u.distance(rc) - p.ROD_D / 2, 2)
        qc["rod_hole_wall_to_outside_mm"] = round(prof.exterior.distance(rc) - p.ROD_D / 2 - p.ROD_HOLE_CLR, 2)
        qc["rod_hole_wall_to_pocket_mm"] = round(pk.distance(rc) - p.ROD_D / 2 - p.ROD_HOLE_CLR, 2)
        ok &= (qc["rod_clearance_to_wood_mm"] > 1.0 and qc["rod_hole_wall_to_outside_mm"] > 2.5
               and qc["rod_hole_wall_to_pocket_mm"] >= 1.5)
    # 4) kortgeometri
    stack_max = max(a + b * p.CARD_W for (_, a, b) in cards) + p.CARD_T
    stack_max = max(stack_max, max(a for (_, a, b) in cards) + p.CARD_T)
    qc["card_pitch_mm"] = round(pitch, 2)
    qc["cards_total"] = 2 * p.N_ROW
    qc["visible_strip_per_card_mm"] = round(pitch, 2)
    qc["front_stack_thickness_max_mm"] = round(stack_max, 2)
    qc["front_channel_mm"] = p.C1
    qc["channel_reserve_mm"] = round(p.C1 - stack_max, 2)
    qc["card_twist_deg_max_(stiv_stabelmodell)"] = round(max(abs(math.degrees(math.atan(b))) for (_, a, b) in cards), 2)
    vis = {}
    for al in (15, 20, 25, 30, 35, 40, 45, 50, 55, 60):
        vis[al] = round(visibility(p, sec, stack_max, al), 1)
    qc["back_row_visible_mm_vs_view_angle"] = vis
    qc["support_front_cards_pct"] = round(100 * (p.DU + p.LIP2) / p.CARD_H, 1)
    qc["support_back_cards_pct"] = round(100 * p.H2 / p.CARD_H, 1)
    # 5) mål
    allb = np.vstack([tm.bounds for tm in meshes.values()])
    mn, mx = allb.min(0), allb.max(0)
    qc["overall_LxDxH_mm"] = [round(mx[0] - mn[0], 2), round(mx[1] - mn[1], 2), round(mx[2] - mn[2], 2)]
    cb = np.array([tm.bounds for tm in cards_tm])
    qc["card_top_z_mm"] = round(cb[:, 1, 2].max(), 1)
    # 6) masse og stabilitet
    mass_w = sum(parts3d[n].volume for n in parts3d) * p.RHO_PLY
    mass_c = (caps[0].volume + caps[1].volume) * p.RHO_CAP
    mass_k = len(cards_tm) * p.CARD_MASS
    com = np.zeros(3)
    tot = 0
    for n in parts3d:
        m_ = parts3d[n].volume * p.RHO_PLY
        com += m_ * parts3d[n].center_mass
        tot += m_
    for c in caps:
        m_ = c.volume * p.RHO_CAP
        com += m_ * c.center_mass
        tot += m_
    for c in cards_tm:
        com += p.CARD_MASS * c.center_mass
        tot += p.CARD_MASS
    # uten stang (først), så med stang
    com0, tot0 = com / tot, tot
    mass_r = 0.0
    if rod_tm is not None:
        mass_r = rod_tm.volume * p.RHO_STEEL
        com += mass_r * rod_tm.center_mass
        tot += mass_r
    com /= tot
    y0, y1 = bottom_contact(prof)
    qc["mass_g"] = {"tre": round(mass_w), "endestykker": round(mass_c), "kort": round(mass_k),
                    "staalstang": round(mass_r), "total": round(tot)}
    ztop0 = np.array([tm.bounds for tm in cards_tm])[:, 1, 2].max()
    qc["without_rod"] = {"total_g": round(tot0),
                         "push_force_to_tip_back_at_card_top_N": round(tot0 / 1000 * 9.81 * (y1 - com0[1]) / ztop0, 2),
                         "tip_angle_backward_deg": round(math.degrees(math.atan((y1 - com0[1]) / com0[2])), 1)}
    qc["com_yz_mm"] = [round(com[1], 1), round(com[2], 1)]
    qc["footprint_y_mm"] = [round(y0, 1), round(y1, 1)]
    tip_f = math.degrees(math.atan((com[1] - y0) / com[2]))
    tip_b = math.degrees(math.atan((y1 - com[1]) / com[2]))
    qc["tip_angle_forward_deg"] = round(tip_f, 1)
    qc["tip_angle_backward_deg"] = round(tip_b, 1)
    ztop = cb[:, 1, 2].max()
    qc["push_force_to_tip_back_at_card_top_N"] = round(tot / 1000 * 9.81 * (y1 - com[1]) / ztop, 2)
    qc["push_force_to_tip_fwd_at_card_top_N"] = round(tot / 1000 * 9.81 * (com[1] - y0) / ztop, 2)
    ok &= tip_f > 15 and tip_b > 15
    qc["wood_length_mm"] = LW
    qc["ALL_OK"] = bool(ok)
    return qc


# ----------------------------------------------------------------------------
# 8. TEGNINGER
# ----------------------------------------------------------------------------
def drawings(sec, p, prof, pk, spade, cards, pitch, qc, outdir):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon as MPoly

    def addpoly(ax, poly, **kw):
        ax.add_patch(MPoly(np.array(poly.exterior.coords), closed=True, **kw))

    th = p.th
    s, c = math.sin(th), math.cos(th)
    # --- sideprofil med mål ---
    fig, ax = plt.subplots(figsize=(11, 8.5))
    addpoly(ax, prof, fc="#222", ec="k", lw=1, alpha=0.9)
    addpoly(ax, pk, fc="#555", ec="#999", lw=0.5)
    cols = {"F": "#7a4a2a", "S1": "#8b5a35", "R1": "#6b3f22", "S2": "#8b5a35", "R2": "#6b3f22"}
    for n in sec.panels_wu:
        pp = sec.panel_poly(n)
        addpoly(ax, pp, fc=cols[n], ec="#f5deb3", lw=0.6)
        cx, cz = pp.centroid.x, pp.centroid.y
        ax.annotate(n, (cx, cz), color="w", fontsize=8, ha="center", va="center", weight="bold")
    if p.ROD_D > 0:
        ry, rz = sec.rod_center()
        addpoly(ax, Point(ry, rz).buffer(p.ROD_D / 2 + p.ROD_HOLE_CLR), fc="#555", ec="#999", lw=0.5)
        addpoly(ax, Point(ry, rz).buffer(p.ROD_D / 2), fc="#aab", ec="k", lw=0.5)
        ax.annotate("stålstang Ø%.0f" % p.ROD_D, (ry, rz), (ry + 6, rz + 12), fontsize=7, color="w",
                    arrowprops=dict(arrowstyle="-", color="w", lw=0.5))
    # kort (sidebilde)
    for row, (uo, wo) in enumerate(((0.0, 0.0), (p.DU, -p.D))):
        wmax = qc["front_stack_thickness_max_mm"] if row == 0 else qc["front_stack_thickness_max_mm"]
        for ww in (0.0, wmax):
            a = sec.W(wo + ww, uo)
            b = sec.W(wo + ww, uo + p.CARD_H)
            ax.plot([a[0], b[0]], [a[1], b[1]], color="#d33" if row == 0 else "#36c", lw=1)
        # indekssone (25 mm fra topp)
        a = sec.W(wo, uo + p.CARD_H - 25)
        b = sec.W(wo, uo + p.CARD_H)
        ax.plot([a[0], b[0]], [a[1], b[1]], color="#fc0", lw=4, alpha=0.7)
    # siktlinje 30° over fremre kort topp
    ft = sec.W(qc["front_stack_thickness_max_mm"], p.CARD_H)
    for al, colr in ((30, "#0a0"), (45, "#080")):
        ar = math.radians(al)
        L_ = 160
        ax.plot([ft[0] - L_ * math.cos(ar), ft[0] + 60 * math.cos(ar)],
                [ft[1] + L_ * math.sin(ar), ft[1] - 60 * math.sin(ar)], "--", color=colr, lw=0.8)
        ax.text(ft[0] - 40 * math.cos(ar), ft[1] + 40 * math.sin(ar) + 2, "sikt %d°" % al, color=colr, fontsize=8)
    ax.axhline(0, color="k", lw=0.8)
    yb = prof.bounds
    # målsetting
    def dim(x0, y0_, x1, y1_, txt, off=(0, 0)):
        ax.annotate("", (x0, y0_), (x1, y1_), arrowprops=dict(arrowstyle="<->", lw=0.7))
        ax.text((x0 + x1) / 2 + off[0], (y0_ + y1_) / 2 + off[1], txt, fontsize=8, ha="center",
                bbox=dict(fc="w", ec="none", alpha=0.8))
    dim(yb[0], -8, yb[2], -8, "dybde endestykke %.1f" % (yb[2] - yb[0]))
    dim(yb[2] + 8, 0, yb[2] + 8, yb[3], "høyde %.1f" % yb[3], off=(0, 0))
    fig.suptitle("θ = %.0f° (kort/ryggstø fra loddrett) · ΔU = %.0f · D = %.0f · T = %.2f · klaring %.2f/side"
            % (p.THETA, p.DU, p.D, p.T, p.CLR), fontsize=9, y=0.02)
    ax.set_aspect("equal")
    ax.set_xlim(yb[0] - 30, yb[2] + 40)
    ax.set_ylim(-18, qc["card_top_z_mm"] + 15)
    ax.set_title("Sideprofil – endestykke (svart), lomme (grå), trepaneler, kort (rød=fremre, blå=bakre, gul=indekssone)")
    ax.set_xlabel("y [mm]"); ax.set_ylabel("z [mm]")
    ax.grid(alpha=0.2)
    fig.tight_layout()
    fig.savefig(os.path.join(outdir, "maaltegning_sideprofil.png"), dpi=160)
    fig.savefig(os.path.join(outdir, "maaltegning_sideprofil.svg"))
    plt.close(fig)

    # --- lommedetalj (forstørret) ---
    fig, ax = plt.subplots(figsize=(8, 8))
    addpoly(ax, pk, fc="#bbb", ec="k", lw=0.5)
    for n in sec.panels_wu:
        addpoly(ax, sec.panel_poly(n), fc=cols[n], ec="k", lw=0.3, alpha=0.9)
    r1 = sec.panel_poly("R1").centroid
    ax.set_xlim(r1.x - 25, r1.x + 25); ax.set_ylim(r1.y - 45, r1.y + 5)
    ax.set_aspect("equal"); ax.grid(alpha=0.3)
    ax.set_title("Lommedetalj: klaring %.2f mm/side + hjørneavlastning R%.1f" % (p.CLR, p.RELIEF_R))
    fig.tight_layout(); fig.savefig(os.path.join(outdir, "detalj_lomme.png"), dpi=160); plt.close(fig)

    # --- endestykke ytterside ---
    fig, ax = plt.subplots(figsize=(8, 7))
    addpoly(ax, prof, fc="#1a1a1a", ec="k")
    addpoly(ax, spade, fc="#444", ec="#666")
    ax.set_aspect("equal"); ax.set_title("Endestykke, ytterside med sparsymbol"); ax.axis("off")
    fig.tight_layout(); fig.savefig(os.path.join(outdir, "endestykke_ytterside.png"), dpi=140); plt.close(fig)

    # --- synlighetsstudie (θ) ---
    fig, ax = plt.subplots(figsize=(8, 5))
    als = np.linspace(15, 60, 46)
    for thd in (10, 15, 20, 25, 30):
        vv = [p.DU + (p.D + qc["front_stack_thickness_max_mm"]) * math.tan(math.radians(a - thd)) for a in als]
        ax.plot(als, vv, label="θ = %d°%s" % (thd, " (valgt)" if thd == p.THETA else ""),
                lw=2.5 if thd == p.THETA else 1)
    ax.axhline(25, color="r", ls="--", lw=1); ax.text(16, 26, "min. for indeks (rang+farge) ≈ 25 mm", color="r", fontsize=8)
    ax.axvspan(30, 55, color="g", alpha=0.07); ax.text(31, 5, "typisk siktvinkel ved spillebord 30–55°", fontsize=8)
    ax.set_xlabel("siktvinkel ned mot holderen [grader fra horisontal]")
    ax.set_ylabel("synlig del av bakre kort [mm]")
    ax.set_ylim(0, 90); ax.legend(); ax.grid(alpha=0.3)
    ax.set_title("Synlighet bakre rad (ΔU=%.0f, D=%.0f)" % (p.DU, p.D))
    fig.tight_layout(); fig.savefig(os.path.join(outdir, "synlighetsstudie.png"), dpi=150); plt.close(fig)


# ----------------------------------------------------------------------------
# 9. HOVEDPROGRAM
# ----------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tykkelse", type=float, default=None)
    ap.add_argument("--kerf", type=float, default=None)
    ap.add_argument("--klaring", type=float, default=None)
    ap.add_argument("--theta", type=float, default=None)
    ap.add_argument("--kort-bredde", type=float, default=None)
    ap.add_argument("--kort-hoyde", type=float, default=None)
    ap.add_argument("--ut", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    ap.add_argument("--kun-produksjon", action="store_true", help="hopp over QC/tegninger/render-data")
    a = ap.parse_args()
    p = P()
    if a.tykkelse: p.T = a.tykkelse
    if a.kerf is not None: p.KERF = a.kerf
    if a.klaring is not None: p.CLR = a.klaring
    if a.theta: p.THETA = a.theta
    if a.kort_bredde: p.CARD_W = a.kort_bredde
    if a.kort_hoyde:
        # skaler nivåforskjell og ryggstøtter med korthøyden
        k = a.kort_hoyde / p.CARD_H
        p.CARD_H = a.kort_hoyde; p.DU *= k; p.H2 *= k
    out = os.path.abspath(a.ut)
    d_stl = os.path.join(out, "STL"); d_svg = os.path.join(out, "SVG_LIGHTBURN")
    d_cad = os.path.join(out, "CAD_SOURCE"); d_doc = os.path.join(out, "DOKUMENTASJON")
    d_ren = os.path.join(out, "RENDER")
    for d in (d_stl, d_svg, d_cad, d_doc, d_ren):
        os.makedirs(d, exist_ok=True)

    import cadquery as cq
    log = []
    sec = Section(p)
    LW = p.L - 2 * (p.T_CAP - p.POCKET)
    prof = sec.cap_profile_rounded()

    # --- endestykker ---
    capL, spade, sh = build_cap(sec, p, log)
    capR = capL.mirror("YZ").translate((p.L, 0, 0))
    tag = "T%.2f" % p.T
    # STL i PRINTORIENTERING: innerflate (lommer) ned mot byggeplata, sparsymbol opp
    capL_print = capL.rotate((0, 0, 0), (0, 1, 0), 90).translate((0, 0, p.T_CAP))
    capR_print = capR.rotate((0, 0, 0), (0, 1, 0), -90).translate((0, 0, -(p.L - p.T_CAP)))
    cq.exporters.export(capL_print, os.path.join(d_stl, "endestykke_VENSTRE.stl"), tolerance=0.01, angularTolerance=0.1)
    cq.exporters.export(capR_print, os.path.join(d_stl, "endestykke_HOYRE.stl"), tolerance=0.01, angularTolerance=0.1)
    cq.exporters.export(capL, os.path.join(d_cad, "endestykke_VENSTRE.step"))
    cq.exporters.export(capR.translate((-p.L + p.T_CAP, 0, 0)), os.path.join(d_cad, "endestykke_HOYRE.step"))
    tf = build_testframe(sec, p)
    # samme printorientering som endestykket: lommeåpningen ned mot platen
    tf_print = tf.rotate((0, 0, 0), (0, 1, 0), 90).translate((0, 0, 7.2))
    cq.exporters.export(tf_print, os.path.join(d_stl, "TEST_passformramme.stl"), tolerance=0.01, angularTolerance=0.1)
    cc = build_clearance_coupon(p)
    cq.exporters.export(cc, os.path.join(d_stl, "TEST_klaring_spor.stl"), tolerance=0.01, angularTolerance=0.1)

    # --- trepaneler 3D ---
    panels_cq = {}
    for n in sec.panels_wu:
        poly = sec.panel_poly(n)
        panels_cq[n] = cq_poly(cq.Workplane("YZ").workplane(offset=p.T_CAP - p.POCKET), poly).extrude(LW)
    asm = cq.Assembly(name="kortholder")
    asm.add(capL, name="endestykke_venstre", color=cq.Color(0.05, 0.05, 0.05))
    asm.add(capR, name="endestykke_hoyre", color=cq.Color(0.05, 0.05, 0.05))
    for n, s_ in panels_cq.items():
        asm.add(s_, name="panel_" + n, color=cq.Color(0.36, 0.22, 0.12))
    rod_cq = None
    if p.ROD_D > 0:
        ry, rz = sec.rod_center()
        rod_len = p.L - 2 * (p.T_CAP - p.ROD_HOLE_DEPTH) - 1.0
        rod_cq = (cq.Workplane("YZ").workplane(offset=(p.L - rod_len) / 2).center(ry, rz)
                  .circle(p.ROD_D / 2).extrude(rod_len))
        asm.add(rod_cq, name="staalstang", color=cq.Color(0.6, 0.6, 0.62))
    asm.save(os.path.join(d_cad, "kortholder_sammenstilling.step"))

    # --- laser ---
    files = make_svgs(sec, p, d_svg, LW)

    if a.kun_produksjon:
        print("\n".join(log)); return

    # --- QC ---
    import trimesh
    parts3d = {n: tri_of(s_) for n, s_ in panels_cq.items()}
    rod_tm = tri_of(rod_cq) if rod_cq is not None else None
    capLm, capRm = tri_of(capL), tri_of(capR)
    pitch, cards = card_layout(p)
    cards_tm = []
    for row in range(2):
        for (xi, aa, bb) in cards:
            cards_tm.append(card_mesh(p, sec, row, xi, aa, bb))
    qc = run_qc(sec, p, parts3d, (capLm, capRm), cards_tm, prof, LW, pitch, cards, log, rod_tm)
    qc["svg_files"] = {k: v for k, v in files.items()}
    qc["spade_height_mm"] = round(sh, 1)
    qc["spade_bottom_center_wu"] = [round(v, 3) for v in sec.spade_wu]
    qc["y1_z1"] = [round(sec.y1, 4), round(sec.z1, 4)]
    qc["feet_y_rel"] = [round(v, 3) for v in getattr(sec, "feet_rel", [])]
    qc["params"] = asdict(p)
    qc["panels"] = {n: {"beskrivelse": sec.desc[n], "lengde": LW, "bredde": round(sec.panel_width(n), 2),
                        "tykkelse": p.T} for n in sec.panels_wu}
    qc["cap_profile_bounds"] = [round(v, 2) for v in prof.bounds]
    tfm = tri_of(tf); ccm = tri_of(cc)
    qc["test_meshes"] = {"passformramme": {"watertight": bool(tfm.is_watertight)},
                         "klaring_spor": {"watertight": bool(ccm.is_watertight)}}
    with open(os.path.join(d_doc, "qc_rapport.json"), "w") as f:
        json.dump(qc, f, indent=2, ensure_ascii=False, default=str)

    drawings(sec, p, prof, sec.pocket(), spade, cards, pitch, qc, d_doc)

    # --- scenedata for rendering ---
    rd = os.path.join(d_ren, "_scene")
    os.makedirs(rd, exist_ok=True)
    capLm.export(os.path.join(rd, "capL.stl")); capRm.export(os.path.join(rd, "capR.stl"))
    th = p.th
    scene = {"panels": {}, "cards": [], "L": p.L, "LW": LW, "T": p.T, "theta": p.THETA,
             "pocket_x0": p.T_CAP - p.POCKET, "bounds": qc["overall_LxDxH_mm"]}
    for n, (w0, w1, u0, u1) in sec.panels_wu.items():
        scene["panels"][n] = {"w0": w0, "w1": w1, "u0": u0, "u1": u1}
    scene["frame"] = {"y1": sec.y1, "z1": sec.z1}
    k = 0
    for row in range(2):
        for (xi, aa, bb) in cards:
            scene["cards"].append({"row": row, "x": xi, "a": aa + 0.01, "b": bb,
                                   "u0": (0.0 if row == 0 else p.DU) + 0.02,
                                   "w0": 0.0 if row == 0 else -p.D})
            k += 1
    scene["card"] = {"w": p.CARD_W, "h": p.CARD_H, "t": p.CARD_T}
    if p.ROD_D > 0:
        ry, rz = sec.rod_center()
        scene["rod"] = {"d": p.ROD_D, "len": p.L - 2 * (p.T_CAP - p.ROD_HOLE_DEPTH) - 1.0, "y": ry, "z": rz}
    with open(os.path.join(rd, "scene.json"), "w") as f:
        json.dump(scene, f, indent=1)

    print("\n".join(log))
    print(json.dumps({k_: qc[k_] for k_ in ("ALL_OK", "overall_LxDxH_mm", "interference_mm3_parts",
                                            "interference_mm3_cards", "pocket_clearance_min_max",
                                            "cap_wall_min_mm", "card_pitch_mm", "front_stack_thickness_max_mm",
                                            "back_row_visible_mm_vs_view_angle", "mass_g",
                                            "tip_angle_forward_deg", "tip_angle_backward_deg",
                                            "push_force_to_tip_back_at_card_top_N", "panels", "card_top_z_mm",
                                            "meshes")}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
