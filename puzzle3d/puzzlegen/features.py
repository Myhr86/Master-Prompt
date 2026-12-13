"""Boolean features applied to base piece solids with manifold3d.

* Interior identification numbers (recessed, following the inner curvature,
  readable when looking at the inside of the piece, with an arrow pointing
  toward the top pole).
* Pull boss on the outside of the final piece (hidden by the display stand).
* Snap detents: bump on the final piece, matching dimple in its neighbour.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import shapely
import trimesh
from manifold3d import CrossSection, Manifold, Mesh64
from shapely.geometry import Polygon

from .surface import Chart, make_frame


# --------------------------------------------------------------- conversions
def to_manifold(V: np.ndarray, F: np.ndarray) -> Manifold:
    m = Manifold(Mesh64(vert_properties=np.asarray(V, np.float64), tri_verts=np.asarray(F, np.uint64)))
    if m.status().name != "NoError":
        raise RuntimeError(f"mesh is not a valid manifold: {m.status()}")
    return m


def to_trimesh(m: Manifold) -> trimesh.Trimesh:
    """Manifold -> trimesh with Manifold's vertex merge vectors applied, so that
    positionally coincident vertices are shared (watertight even after STL I/O)."""
    # collapse needle/sliver triangles left by Booleans (edges < 1 micron); keeps manifoldness
    m = m.simplify(1e-3)
    mesh = m.to_mesh64()
    mesh.merge()
    V = np.asarray(mesh.vert_properties)[:, :3]
    F = np.asarray(mesh.tri_verts).astype(np.int64)
    mf, mt = np.asarray(mesh.merge_from_vert), np.asarray(mesh.merge_to_vert)
    if len(mf):
        remap = np.arange(len(V))
        remap[mf] = mt
        F = remap[F]
    used = np.unique(F)
    inv = np.full(len(V), -1)
    inv[used] = np.arange(len(used))
    return trimesh.Trimesh(V[used], inv[F], process=False)


# --------------------------------------------------------------- text
@lru_cache(maxsize=256)
def _glyph_polys(text: str, height: float, font: str):
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath

    fam, _, wt = font.partition(":")
    fp = FontProperties(family=fam or "DejaVu Sans", weight=wt or "bold")
    tp = TextPath((0, 0), text, size=height, prop=fp)
    polys = [np.asarray(p) for p in tp.to_polygons() if len(p) >= 3]
    polys = _evenodd_orient(polys)
    allp = np.vstack(polys)
    lo, hi = allp.min(0), allp.max(0)
    c = 0.5 * (lo + hi)
    return [p - c for p in polys], tuple(hi - lo)


def _evenodd_orient(polys):
    """Orient contours for a Positive fill rule from even-odd semantics:
    contours at even containment depth CCW, odd depth CW."""
    shp = [Polygon(p) for p in polys]
    out = []
    for i, p in enumerate(polys):
        depth = sum(1 for j, q in enumerate(shp) if j != i and q.contains(shp[i].representative_point())
                    and q.area > shp[i].area)
        x, y = p[:, 0], p[:, 1]
        area2 = np.dot(x, np.roll(y, -1)) - np.dot(np.roll(x, -1), y)
        ccw = area2 > 0
        want_ccw = depth % 2 == 0
        out.append(p if ccw == want_ccw else p[::-1].copy())
    return out


def label_polygons(text: str, height: float, font: str, arrow: bool):
    """Polygons (EvenOdd) of the label centred at the origin; +y = 'up'."""
    polys, (w, h) = _glyph_polys(text, height, font)
    polys = [p.copy() for p in polys]
    if arrow:
        a = 0.45 * height
        y0 = h / 2 + 0.35 * height
        tri = np.array([[-a / 2, y0], [a / 2, y0], [0, y0 + 0.8 * a]])
        polys = [p - [0, 0.3 * height] for p in polys] + [tri - [0, 0.3 * height]]
        h = h + 0.35 * height + 0.8 * a
    return polys, (w, h)


def engrave_label(piece: Manifold, chart: Chart, text: str, center_uv, up_uv, height: float,
                  depth: float, thickness: float, font: str, arrow: bool,
                  outside=False) -> Manifold:
    """Recess ``text`` into the inner (or outer) surface of ``piece``."""
    polys, _ = label_polygons(text, height, font, arrow)
    # The 3D warp below must preserve orientation (a reflection would turn the
    # cutter inside-out).  Readability is obtained by mirroring the 2D glyphs
    # (x -> -x, contour order reversed to keep the winding) instead.
    polys = [np.column_stack([-p[::-1, 0], p[::-1, 1]]) for p in polys]
    cs = CrossSection([p.astype(np.float64) for p in polys])
    over = 0.6
    solid = Manifold.extrude(cs, depth + over).translate((0, 0, -over)).refine_to_length(0.8)
    up = np.asarray(up_uv, float)
    up /= np.linalg.norm(up)
    right_o = np.array([up[1], -up[0]])        # 'right' when the surface is viewed from outside
    # inside:  (right_o, up, +axis) is right-handed; mirrored glyphs read correctly from inside
    # outside: (-right_o, up, -axis) is right-handed; double mirror reads correctly from outside
    right = -right_o if outside else right_o
    cu = np.asarray(center_uv, float)

    def warp(X):
        X = np.asarray(X, float)
        uv = cu + X[:, :1] * right + X[:, 1:2] * up
        z = X[:, 2]
        d = z if outside else thickness - z
        return chart.lift(uv, d)

    cutter = solid.warp_batch(warp)
    return piece - cutter


def label_spot(poly, text_wh, margin=1.2):
    """Centre (pole of inaccessibility) and scale factor so the label fits inside ``poly``."""
    try:
        mic = shapely.maximum_inscribed_circle(poly, tolerance=0.05)
        c = np.array(mic.coords[0])
        r = mic.length
    except Exception:  # pragma: no cover - older shapely
        p = poly.representative_point()
        c = np.array([p.x, p.y])
        r = poly.exterior.distance(p)
    half_diag = 0.5 * float(np.hypot(*text_wh))
    scale = min(1.0, max(0.0, r - margin) / max(half_diag, 1e-9))
    return c, scale, r


# --------------------------------------------------------------- final piece
def frame_matrix(origin, axis, hint=(1, 0, 0)):
    e1, e2, a = make_frame(axis, hint)
    M = np.zeros((3, 4))
    M[:, 0], M[:, 1], M[:, 2], M[:, 3] = e1, e2, a, origin
    return M


def pull_boss(origin, axis, diameter, height, thickness, chamfer=0.6) -> Manifold:
    r = diameter / 2
    base = Manifold.cylinder(height + thickness / 2 - chamfer, r, r, 64).translate((0, 0, -thickness / 2))
    tip = Manifold.cylinder(chamfer, r, r - chamfer, 64).translate((0, 0, height - chamfer))
    return (base + tip).transform(frame_matrix(origin, axis))


def detent_spheres(centres, radius, extra=0.0):
    out = Manifold()
    for c in centres:
        out = out + Manifold.sphere(radius + extra, 40).translate(tuple(np.asarray(c, float)))
    return out
