"""Faceted display stand with a cradle matching the bottom of the puzzle shape.

Gem-like two-tier faceted base (the upper tier is rotated by half a facet),
a cradle cut by revolving the puzzle's own bottom profile offset by
``cradle_clearance`` (works for any revolution shape), and a central recess
for the final piece's pull boss.  Prints upright with no supports: the cradle
and recess are upward-facing, and the bottom edge carries an elephant's-foot
chamfer.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import trimesh
from manifold3d import CrossSection, Manifold

from . import features as feat


@dataclass
class StandResult:
    mesh_print: trimesh.Trimesh       # stand in print orientation (bottom on z=0)
    mesh_assembled: trimesh.Trimesh   # stand in puzzle coordinates
    offset: float                     # puzzle z-shift when sitting in the stand
    info: dict


def build_stand(puzzle) -> StandResult:
    cfg = puzzle.cfg
    sc = cfg.stand
    surf = puzzle.surf
    n = sc.facets
    H = sc.height
    ch = sc.chamfer

    # cradle rim radius at the requested depth
    zmin = surf.zmin
    k = np.searchsorted(surf.z[: len(surf.z) // 2], zmin + sc.cradle_depth)
    rim = float(surf.rho[min(k, len(surf.rho) - 1)]) + sc.cradle_clearance
    top_r = max(sc.top_radius, (rim + 2.5) / math.cos(math.pi / n))
    base_r = max(sc.base_radius, top_r * 1.15)
    h1 = 0.42 * H
    mid_r = 0.5 * (base_r + top_r) / math.cos(math.pi / (2 * n)) * 0.98

    def gon(r, rot=0.0):
        return CrossSection.circle(r, n).rotate(rot)

    tier0 = Manifold.extrude(gon(base_r - ch), ch, scale_top=(base_r / (base_r - ch), base_r / (base_r - ch)))
    tier1 = Manifold.extrude(gon(base_r), h1 - ch, scale_top=(mid_r / base_r, mid_r / base_r)).translate((0, 0, ch))
    rot = 180.0 / n
    r2 = mid_r * math.cos(math.pi / n)
    tier2 = Manifold.extrude(gon(r2, rot), H - h1, scale_top=(top_r / r2, top_r / r2)).translate((0, 0, h1))
    body = tier0 + tier1 + tier2

    # cradle: revolve the bottom of the (outer) profile offset by the clearance
    offset = (H - sc.cradle_depth) - zmin
    c = sc.cradle_clearance
    sel = surf.z <= zmin + sc.cradle_depth + 8.0
    sel &= np.arange(len(surf.z)) < len(surf.z) // 2 + 1
    r_off = surf.rho[sel] + c * surf.nr[sel]
    z_off = surf.z[sel] + c * surf.nz[sel] + offset
    step = max(1, len(r_off) // 400)
    r_off, z_off = r_off[::step], z_off[::step]
    poly = [(0.0, z_off[0])] + list(zip(np.maximum(r_off, 0.0), z_off)) + [(r_off[-1], H + 20), (0.0, H + 20)]
    cs = CrossSection([np.array(poly)])
    cradle = Manifold.revolve(cs, 160)
    body = body - cradle

    fp = cfg.final_piece
    final = puzzle.final_face
    if fp.pull_boss and final.axis[2] < 0:
        rr = fp.boss_diameter / 2 + 0.7
        depth = fp.boss_height + 1.0
        zb = (H - sc.cradle_depth) - depth
        body = body - Manifold.cylinder(H, rr, rr, 64).translate((0, 0, zb))
    m_print = feat.to_trimesh(body)
    m_asm = m_print.copy()
    m_asm.apply_translation((0, 0, -offset))

    # stability: puzzle centre of mass ~ geometric centre of the shell (z = 0 in puzzle coords)
    com_h = offset  # height of the puzzle's centre above the table
    inr = base_r * math.cos(math.pi / n)
    tip = math.degrees(math.atan2(inr, com_h))
    info = dict(height=H, base_circumradius=round(base_r, 2), top_circumradius=round(top_r, 2),
                cradle_rim_radius=round(rim, 2), cradle_depth=sc.cradle_depth, puzzle_lift=round(offset, 2),
                tip_angle_deg=round(tip, 1), volume_cm3=round(m_print.volume / 1000, 1))
    return StandResult(m_print, m_asm, offset, info)
