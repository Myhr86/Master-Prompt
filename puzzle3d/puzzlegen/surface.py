"""Exact surface of revolution with offset surfaces, closest points and ray lifting.

Parameterisation: (s, phi) where s is meridian arc length from the bottom pole
(s = 0) to the top pole (s = L) and phi is the azimuth.  The outward normal
field is well defined everywhere, including at the poles, so no UV
degeneracy enters the geometry: the poles are simply points with a normal.

Offset surfaces (the shell interior, chamfer levels) are handled implicitly:
a point P lies on the offset surface at depth ``d`` when the signed distance
to the outer surface equals ``-d``.
"""
from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree

from .shapes import profile_for


class RevolutionSurface:
    def __init__(self, rho_raw: np.ndarray, z_raw: np.ndarray, spacing: float = 0.005):
        seg = np.hypot(np.diff(rho_raw), np.diff(z_raw))
        s_raw = np.concatenate([[0.0], np.cumsum(seg)])
        self.length = float(s_raw[-1])
        n = int(np.ceil(self.length / spacing)) + 1
        self.s = np.linspace(0.0, self.length, n)
        self.rho = np.interp(self.s, s_raw, rho_raw)
        self.z = np.interp(self.s, s_raw, z_raw)
        self.rho[0] = 0.0
        self.rho[-1] = 0.0
        # unit tangent (d rho/ds, dz/ds) and outward normal (dz/ds, -d rho/ds)
        tr = np.gradient(self.rho, self.s)
        tz = np.gradient(self.z, self.s)
        nrm = np.hypot(tr, tz)
        self.tr, self.tz = tr / nrm, tz / nrm
        self.nr, self.nz = self.tz.copy(), -self.tr.copy()
        # exact pole normals
        self.nr[0], self.nz[0] = 0.0, -1.0
        self.nr[-1], self.nz[-1] = 0.0, 1.0
        self._tree = cKDTree(np.column_stack([self.rho, self.z]))
        # cumulative area A(s) = int 2 pi rho ds
        da = 2 * np.pi * 0.5 * (self.rho[1:] + self.rho[:-1]) * np.diff(self.s)
        self.area_cum = np.concatenate([[0.0], np.cumsum(da)])
        self.zmin, self.zmax = float(self.z.min()), float(self.z.max())
        self.rmax = float(self.rho.max())

    @classmethod
    def from_config(cls, shape_cfg) -> "RevolutionSurface":
        rho, z = profile_for(shape_cfg)
        return cls(rho, z)

    # ---------------------------------------------------------------- profile
    def _interp(self, arr, s):
        return np.interp(s, self.s, arr)

    def r(self, s):
        return self._interp(self.rho, s)

    def area_between(self, s0, s1):
        return float(self._interp(self.area_cum, s1) - self._interp(self.area_cum, s0))

    def s_for_area(self, area, from_top=False):
        if from_top:
            return float(np.interp(self.area_cum[-1] - area, self.area_cum, self.s))
        return float(np.interp(area, self.area_cum, self.s))

    @property
    def total_area(self):
        return float(self.area_cum[-1])

    # --------------------------------------------------------------- 3D eval
    def point(self, s, phi):
        s = np.asarray(s, float)
        phi = np.asarray(phi, float)
        rr = self._interp(self.rho, s)
        return np.stack([rr * np.cos(phi), rr * np.sin(phi), self._interp(self.z, s)], axis=-1)

    def normal(self, s, phi):
        s = np.asarray(s, float)
        phi = np.asarray(phi, float)
        nr = self._interp(self.nr, s)
        nz = self._interp(self.nz, s)
        n = np.stack([nr * np.cos(phi), nr * np.sin(phi), nz], axis=-1)
        return n / np.linalg.norm(n, axis=-1, keepdims=True)

    def meridian_tangent(self, s, phi):
        """Unit tangent pointing toward increasing s (toward the top pole)."""
        tr = self._interp(self.tr, s)
        tz = self._interp(self.tz, s)
        return np.stack([tr * np.cos(phi), tr * np.sin(phi), tz], axis=-1)

    # ---------------------------------------------------------- closest point
    def closest(self, P):
        """Closest point data for 3D points P (..., 3).

        Returns s, phi, signed distance (positive outside), unit normal at foot.
        Valid for points within the medial-axis distance of the surface.
        """
        P = np.asarray(P, float)
        shp = P.shape[:-1]
        Q = P.reshape(-1, 3)
        rho_q = np.hypot(Q[:, 0], Q[:, 1])
        z_q = Q[:, 2]
        phi = np.arctan2(Q[:, 1], Q[:, 0])
        _, idx = self._tree.query(np.column_stack([rho_q, z_q]))
        s = self.s[idx]
        for _ in range(2):  # tangent projection refinement
            pr, pz = self._interp(self.rho, s), self._interp(self.z, s)
            tr, tz = self._interp(self.tr, s), self._interp(self.tz, s)
            s = np.clip(s + (rho_q - pr) * tr + (z_q - pz) * tz, 0.0, self.length)
        pr, pz = self._interp(self.rho, s), self._interp(self.z, s)
        nr, nz = self._interp(self.nr, s), self._interp(self.nz, s)
        sd = (rho_q - pr) * nr + (z_q - pz) * nz
        n3 = np.column_stack([nr * np.cos(phi), nr * np.sin(phi), nz])
        n3 /= np.linalg.norm(n3, axis=1, keepdims=True)
        return (s.reshape(shp), phi.reshape(shp), sd.reshape(shp), n3.reshape(shp + (3,)))

    def signed_distance(self, P):
        return self.closest(P)[2]

    def project(self, P, depth=0.0):
        """Closest-point projection onto the offset surface at ``depth``."""
        s, phi, sd, n = self.closest(P)
        return np.asarray(P) - (sd + depth)[..., None] * n

    # -------------------------------------------------------------- ray lift
    def lift(self, Q, d, depth=0.0, iters=12, tol=1e-9):
        """Move points Q along direction(s) d until they lie on the offset surface at ``depth``.

        Solves sd(Q + lam d) = -depth with Newton's method (vectorised).
        """
        Q = np.atleast_2d(np.asarray(Q, float))
        d = np.broadcast_to(np.asarray(d, float), Q.shape)
        depth = np.broadcast_to(np.asarray(depth, float), Q.shape[:1])
        lam = np.zeros(len(Q))
        for _ in range(iters):
            X = Q + lam[:, None] * d
            _, _, sd, n = self.closest(X)
            f = sd + depth
            denom = np.einsum("ij,ij->i", n, d)
            denom = np.where(np.abs(denom) < 0.2, np.sign(denom + 1e-12) * 0.2, denom)
            step = f / denom
            lam -= step
            if np.max(np.abs(f)) < tol:
                break
        X = Q + lam[:, None] * d
        res = np.abs(self.signed_distance(X) + depth)
        if res.max() > 1e-5:
            raise RuntimeError(f"ray lift did not converge (residual {res.max():.2e})")
        return X


def make_frame(axis, hint):
    """Orthonormal frame (e1, e2, axis) with e1 close to ``hint`` and e1 x e2 = axis."""
    a = np.asarray(axis, float)
    a = a / np.linalg.norm(a)
    h = np.asarray(hint, float)
    e1 = h - np.dot(h, a) * a
    if np.linalg.norm(e1) < 1e-9:
        h = np.array([1.0, 0, 0]) if abs(a[0]) < 0.9 else np.array([0, 1.0, 0])
        e1 = h - np.dot(h, a) * a
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(a, e1)
    return e1, e2, a


class Chart:
    """Orthographic tangent-plane chart: plane through ``origin`` perpendicular to ``axis``.

    project: 3D -> 2D (u, v); lift: 2D -> 3D on an offset surface by a ray along ``axis``.
    Near-isometric close to the origin; used for local design (connectors) and
    for triangulating piece faces.
    """

    def __init__(self, surf: RevolutionSurface, origin, axis, hint):
        self.surf = surf
        self.origin = np.asarray(origin, float)
        self.e1, self.e2, self.axis = make_frame(axis, hint)

    def project(self, P):
        D = np.asarray(P, float) - self.origin
        return np.stack([D @ self.e1, D @ self.e2], axis=-1)

    def to3d(self, uv):
        uv = np.asarray(uv, float)
        return self.origin + uv[..., :1] * self.e1 + uv[..., 1:2] * self.e2

    def lift(self, uv, depth=0.0):
        return self.surf.lift(self.to3d(uv), self.axis, depth)
