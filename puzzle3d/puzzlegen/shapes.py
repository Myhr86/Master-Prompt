"""Shape catalogue.

Every shape is a convex surface of revolution around the z axis, described by a
meridian profile (rho, z) running from the bottom pole (rho=0) to the top pole.
The profile must be G1-continuous with a minimum radius of curvature larger
than the shell thickness (so the inner offset surface is well defined).

To add a shape: write a function returning dense (rho, z) samples and register
it in ``SHAPES``.  Non-revolution shapes (general ellipsoids, imported meshes)
need a different ``Surface`` implementation with the same interface as
``surface.RevolutionSurface`` and a matching topology builder; see
docs/ARCHITECTURE.md ("Extending to new shapes").
"""
from __future__ import annotations

import numpy as np

from .config import ShapeConfig

N_RAW = 200_001


def _capsule(c: ShapeConfig):
    R = c.diameter / 2.0
    Lc = c.height - c.diameter
    L = np.pi * R + Lc
    s = np.linspace(0.0, L, N_RAW)
    rho = np.empty_like(s)
    z = np.empty_like(s)
    q = np.pi * R / 2.0
    a = s <= q                       # bottom hemisphere
    th = s[a] / R
    rho[a] = R * np.sin(th)
    z[a] = -Lc / 2 - R * np.cos(th)
    b = (s > q) & (s < q + Lc)       # cylinder
    rho[b] = R
    z[b] = -Lc / 2 + (s[b] - q)
    t = s >= q + Lc                  # top hemisphere
    th = (s[t] - q - Lc) / R
    rho[t] = R * np.cos(th)
    z[t] = Lc / 2 + R * np.sin(th)
    return rho, z


def _sphere(c: ShapeConfig):
    R = c.diameter / 2.0
    th = np.linspace(0.0, np.pi, N_RAW)
    return R * np.sin(th), -R * np.cos(th)


def _ellipsoid(c: ShapeConfig):
    a, h = c.diameter / 2.0, c.height / 2.0
    th = np.linspace(0.0, np.pi, N_RAW)
    return a * np.sin(th), -h * np.cos(th)


def _egg(c: ShapeConfig):
    # blunt end at the bottom; k controls asymmetry, normalised to the requested diameter
    k = c.egg_factor
    th = np.linspace(0.0, np.pi, N_RAW)
    rho = np.sin(th) * (1.0 + k * np.cos(th))
    z = -np.cos(th)
    rho *= (c.diameter / 2.0) / rho.max()
    z = (z - z.min()) / (z.max() - z.min()) * c.height - c.height / 2.0
    return rho, z


def _rounded_cylinder(c: ShapeConfig):
    R, re, H = c.diameter / 2.0, c.end_radius, c.height
    flat = R - re
    seg = []
    n = N_RAW // 5
    seg.append((np.linspace(0, flat, n), np.full(n, -H / 2)))
    a = np.linspace(-np.pi / 2, 0, n)
    seg.append((flat + re * np.cos(a), -H / 2 + re + re * np.sin(a)))
    seg.append((np.full(n, R), np.linspace(-H / 2 + re, H / 2 - re, n)))
    a = np.linspace(0, np.pi / 2, n)
    seg.append((flat + re * np.cos(a), H / 2 - re + re * np.sin(a)))
    seg.append((np.linspace(flat, 0, n), np.full(n, H / 2)))
    rho = np.concatenate([s[0] for s in seg])
    z = np.concatenate([s[1] for s in seg])
    return rho, z


SHAPES = {
    "capsule": _capsule,
    "sphere": _sphere,
    "ellipsoid": _ellipsoid,
    "egg": _egg,
    "rounded_cylinder": _rounded_cylinder,
}


def profile_for(c: ShapeConfig):
    if c.type not in SHAPES:
        raise ValueError(f"unknown shape type {c.type!r}; available: {sorted(SHAPES)}")
    return SHAPES[c.type](c)


def regions_for(c: ShapeConfig, surf) -> dict[str, float]:
    """Characteristic meridian positions (arc length s) used to pick calibration edges."""
    L = surf.length
    if c.type == "capsule":
        R = c.diameter / 2
        return {"cylinder": L / 2, "transition": np.pi * R / 2, "pole": 0.0}
    if c.type == "rounded_cylinder":
        return {"cylinder": L / 2, "transition": (c.diameter / 2 - c.end_radius) + c.end_radius * np.pi / 4,
                "pole": 0.0}
    # smooth shapes: middle, mid-latitude, pole
    return {"cylinder": L / 2, "transition": L / 4, "pole": 0.0}
