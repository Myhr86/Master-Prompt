"""Mechanical tolerance model.

Conventions
-----------
* ``clearance`` (config ``tolerance.clearance``) is the TOTAL gap between two
  mating walls, measured perpendicular to the wall.  Each piece's wall is
  offset by ``clearance / 2`` into its own material.
* Wall rulings: in a knob zone the wall is ruled parallel to the insertion
  axis of the piece that is inserted LATER on that edge; near corners the
  ruling blends to the local surface normal.  Consequences:
    - the later piece slides in along its axis with zero geometric
      interference (pure clearance fit);
    - the normal-ruled corner walls form a tapered seat that stops the piece
      from being pushed inward past flush;
    - once all neighbours are placed, the knob undercuts (ruled along
      several different axes) lock the piece in every direction.
* The final piece is retained along its axis only by friction plus optional
  snap detents (bump on the final piece, dimple in the neighbour).  The
  detent interference while sliding is ``detent_interference``; seated, the
  bump rests in a dimple ``0.1 mm`` larger than itself.

This module derives the numbers reported to the user (and used by the
validator), so they live in one place.
"""
from __future__ import annotations

from dataclasses import dataclass

from .config import PuzzleConfig


@dataclass
class ToleranceBudget:
    clearance_total: float
    offset_per_wall: float
    neck_min_outer_face: float      # narrowest male neck at the visible face (after clearance + chamfer)
    neck_min_wall: float            # narrowest male neck on the wall (after clearance)
    undercut_per_side: float        # knob head overhang that resists pull-out (nominal)
    detent_bump_height: float       # bump protrusion beyond the final piece's wall
    detent_interference: float      # interference while sliding past the neighbour wall
    min_shell_at_label: float       # shell thickness remaining under an engraved number
    lead_in_inner: float            # inner chamfer acting as lead-in / elephant's-foot relief

    def as_dict(self):
        return self.__dict__.copy()


def budget(cfg: PuzzleConfig, min_neck_nominal: float | None = None) -> ToleranceBudget:
    t, c, fp = cfg.tolerance, cfg.connector, cfg.final_piece
    neck = min_neck_nominal if min_neck_nominal is not None else c.neck_width
    return ToleranceBudget(
        clearance_total=t.clearance,
        offset_per_wall=t.clearance / 2,
        neck_min_outer_face=neck - t.clearance - 2 * t.chamfer_outer,
        neck_min_wall=neck - t.clearance,
        undercut_per_side=c.head_diameter / 2 - c.neck_width / 2 - t.clearance / 2,
        detent_bump_height=t.clearance + fp.detent_interference,
        detent_interference=fp.detent_interference if fp.detents else 0.0,
        min_shell_at_label=cfg.shell.thickness - (cfg.numbering.depth if cfg.numbering.enabled else 0.0),
        lead_in_inner=t.chamfer_inner,
    )


PRINT_GUIDE = {
    "orientation": "outer (visible) face up, insertion axis = +Z; the piece rests on its inner rim",
    "supports": "tree/organic supports from the build plate only; they touch only the hidden inner face",
    "walls": "3 perimeters (2.4 mm shell becomes effectively solid); 100% infill is fine",
    "layer_height": "0.12-0.16 mm (smoother exterior on the shallow curved tops)",
    "first_layer": "brim 3-5 mm recommended (small contact area at the inner rim corners)",
    "elephants_foot": "inner chamfer already relieves it; keep slicer elephant-foot compensation at 0-0.1 mm",
    "xy_compensation": "leave at 0; tune fit with the calibration set instead",
    "seam": "rear/aligned seam on the wall, not on the knobs",
}
