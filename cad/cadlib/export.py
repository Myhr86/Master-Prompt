"""Eksport til STEP, STL og SVG-forhåndsvisning."""
from __future__ import annotations

from pathlib import Path

import cadquery as cq
from cadquery.occ_impl.exporters import svg as svgmod
from OCP.gp import gp_Dir

# STL-mesh: 0,01 mm lineært avvik er langt under printerens oppløsning.
STL_TOL = 0.01
STL_ANG_TOL = 0.1

_SVG_BASE = {
    "width": 500,
    "height": 380,
    "marginLeft": 20,
    "marginTop": 20,
    "showAxes": False,
    "strokeWidth": -1.0,
    "strokeColor": (40, 40, 40),
    "hiddenColor": (170, 170, 170),
    "showHidden": True,
}

# Kameraretning (fra modellen mot kamera). +Z er alltid opp i bildet.
VIEWS = {
    "iso": (1.0, -1.4, 1.0),
    "front": (0.0, -1.0, 0.0),  # profil i XZ, +X mot høyre
    "side": (1.0, 0.0, 0.0),  # profil i YZ, +Y mot høyre (fronten y=0 til venstre)
}


def _svg(shape: cq.Shape, path: Path, direction) -> None:
    """CadQuery velger tilfeldig "opp"-retning. Her tvinges +Z opp."""
    d = cq.Vector(*direction).normalized()
    x = cq.Vector(0, 0, 1).cross(d)
    x = x.normalized() if x.Length > 1e-9 else cq.Vector(1, 0, 0)
    orig = svgmod.gp_Ax2
    svgmod.gp_Ax2 = lambda pnt, dir_: orig(pnt, dir_, gp_Dir(x.x, x.y, x.z))
    try:
        cq.exporters.export(shape, str(path), opt={**_SVG_BASE, "projectionDir": direction})
    finally:
        svgmod.gp_Ax2 = orig


def export_all(shape: cq.Shape, stem: Path, views=("iso",)) -> list[Path]:
    stem.parent.mkdir(parents=True, exist_ok=True)
    out = []
    step = stem.with_suffix(".step")
    cq.exporters.export(shape, str(step))
    out.append(step)
    stl = stem.with_suffix(".stl")
    cq.exporters.export(shape, str(stl), tolerance=STL_TOL, angularTolerance=STL_ANG_TOL)
    out.append(stl)
    for v in views:
        svg = stem.parent / f"{stem.name}.{v}.svg"
        _svg(shape, svg, VIEWS[v])
        out.append(svg)
    return out
