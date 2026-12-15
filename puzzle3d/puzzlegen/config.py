"""Configuration: typed dataclasses, YAML loading, validation.

All lengths are millimetres. Clearance convention (important):

    ``clearance`` is the TOTAL mating gap between two adjacent walls.
    Each piece's wall is offset by ``clearance / 2`` toward its own interior.
"""
from __future__ import annotations

import copy
import dataclasses as dc
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import yaml


@dataclass
class ShapeConfig:
    type: str = "capsule"            # capsule | sphere | ellipsoid | egg | rounded_cylinder
    height: float = 150.0            # overall height (z extent)
    diameter: float = 90.0           # overall (max) outside diameter
    egg_factor: float = 0.18         # egg only: asymmetry (0 = ellipsoid)
    end_radius: float = 15.0         # rounded_cylinder only: fillet radius at the ends


@dataclass
class ShellConfig:
    thickness: float = 2.4


@dataclass
class LayoutConfig:
    target_pieces: int = 48
    rows: Optional[int] = None                 # ring rows between the polar caps (auto if None)
    columns: Optional[list[int]] = None        # pieces per ring row, bottom to top (auto if None)
    cap_scale: float = 1.0                     # polar cap area relative to the average piece area
    min_edge_length: float = 3.0               # T-junction gaps shorter than this are snapped shut
    assembly_start: str = "top"                # 'top' or 'bottom' cap is piece #1; the other is final
    min_axis_separation_deg: float = 15.0      # min angle between insertion axes of consecutive rows
    max_axis_tilt_deg: float = 25.0            # max tilt of an axis toward the unassembled pole


@dataclass
class ConnectorConfig:
    neck_width: float = 4.6          # narrowest neck width (nominal, before clearance)
    head_diameter: float = 7.4       # knob head diameter (nominal)
    depth: float = 8.6               # baseline to knob tip
    neck_fillet: float = 1.2         # fillet radius where the neck meets the edge baseline
    head_fillet: float = 0.8         # fillet radius where the head meets the neck
    curvature: float = 1.0           # 1.0 = round head; >1 elongated (bulb) head, <1 flattened
    min_edge_length: float = 14.0    # edges shorter than this get no knob
    position_jitter: float = 0.07    # knob position jitter as a fraction of edge length
    size_jitter: float = 0.06        # relative jitter of head/neck size
    skew_jitter_deg: float = 7.0     # head lean jitter
    wobble: float = 0.35             # baseline wobble amplitude (mm) away from the knob
    ruling_ramp: float = 3.0         # length over which wall rulings blend from insertion axis to normal
    knob_zone_margin: float = 0.6    # extra length around the knob kept at insertion-axis rulings


@dataclass
class ToleranceConfig:
    clearance: float = 0.20          # TOTAL gap between mating walls
    chamfer_outer: float = 0.30      # exterior edge chamfer (visible groove + lead-in)
    chamfer_inner: float = 0.35      # interior edge chamfer (elephant's foot + insertion lead-in)
    min_feature: float = 2.6         # minimum allowed width of any feature (knob neck etc.)


@dataclass
class NumberingConfig:
    enabled: bool = True
    text_height: float = 6.0
    depth: float = 0.45              # recess depth into the interior surface
    arrow: bool = True               # small arrow pointing to the top pole (orientation aid)
    font: str = "DejaVu Sans:bold"


@dataclass
class FinalPieceConfig:
    pull_boss: bool = True           # small knob on the outside of the final cap (hidden by the stand)
    boss_diameter: float = 9.0
    boss_height: float = 4.0
    detents: bool = True             # snap bumps on the final cap, dimples on its neighbours
    detent_radius: float = 1.0
    detent_interference: float = 0.18   # radial interference while sliding in (on top of clearance)


@dataclass
class StandConfig:
    enabled: bool = True
    facets: int = 8
    height: float = 26.0
    base_radius: float = 42.0        # circumradius of the bottom polygon
    top_radius: float = 31.0         # circumradius of the top polygon
    cradle_depth: float = 9.0        # how deep the puzzle sits in the cradle
    cradle_clearance: float = 0.6
    chamfer: float = 0.8


@dataclass
class CalibrationConfig:
    enabled: bool = True
    clearances: list[float] = field(default_factory=lambda: [0.10, 0.15, 0.20, 0.25, 0.30, 0.35])
    regions: list[str] = field(default_factory=lambda: ["cylinder", "transition", "pole"])
    final_lock: bool = True
    final_lock_clearances: Optional[list[float]] = None   # default: same as clearances
    coupon_half_length: float = 9.5
    coupon_width: float = 13.5
    label_height: float = 3.6


@dataclass
class MeshConfig:
    edge_spacing: float = 0.25       # boundary curve sampling (mm)
    face_max_area: float = 1.6       # max triangle area for interior faces (mm^2)


@dataclass
class ExportConfig:
    formats: list[str] = field(default_factory=lambda: ["stl", "3mf", "glb"])
    bed_size: list[float] = field(default_factory=lambda: [220.0, 220.0])
    plate_spacing: float = 4.0
    viewer: bool = True
    renders: bool = True
    step: bool = False               # faceted STEP via OpenCascade (slow, optional)


@dataclass
class ValidationConfig:
    self_intersection: bool = True
    insertion_sweep: bool = True
    locking: bool = True
    gap_samples: int = 400
    strict: bool = True              # refuse to export the puzzle if a hard check fails


@dataclass
class PuzzleConfig:
    name: str = "capsule_48"
    seed: int = 7
    shape: ShapeConfig = field(default_factory=ShapeConfig)
    shell: ShellConfig = field(default_factory=ShellConfig)
    layout: LayoutConfig = field(default_factory=LayoutConfig)
    connector: ConnectorConfig = field(default_factory=ConnectorConfig)
    tolerance: ToleranceConfig = field(default_factory=ToleranceConfig)
    numbering: NumberingConfig = field(default_factory=NumberingConfig)
    final_piece: FinalPieceConfig = field(default_factory=FinalPieceConfig)
    stand: StandConfig = field(default_factory=StandConfig)
    calibration: CalibrationConfig = field(default_factory=CalibrationConfig)
    mesh: MeshConfig = field(default_factory=MeshConfig)
    export: ExportConfig = field(default_factory=ExportConfig)
    validation: ValidationConfig = field(default_factory=ValidationConfig)
    material: str = "PLA+ or PETG"
    nozzle_diameter: float = 0.4
    layer_height: float = 0.16

    # ------------------------------------------------------------------
    def to_dict(self) -> dict:
        return dc.asdict(self)

    def save(self, path: str | Path) -> None:
        Path(path).write_text(yaml.safe_dump(self.to_dict(), sort_keys=False, allow_unicode=True), encoding="utf-8")

    def copy(self) -> "PuzzleConfig":
        return copy.deepcopy(self)

    def validate(self) -> list[str]:
        """Return a list of configuration problems (empty if OK)."""
        p: list[str] = []
        s, t, c = self.shape, self.tolerance, self.connector
        if s.diameter <= 0 or s.height <= 0:
            p.append("shape dimensions must be positive")
        if s.type == "capsule" and s.height < s.diameter:
            p.append("capsule height must be >= diameter")
        if self.shell.thickness < 3 * self.nozzle_diameter:
            p.append(f"shell thickness {self.shell.thickness} < 3 x nozzle ({3*self.nozzle_diameter})")
        if self.shell.thickness >= 0.25 * s.diameter:
            p.append("shell too thick for the diameter")
        if t.chamfer_outer + t.chamfer_inner >= 0.6 * self.shell.thickness:
            p.append("chamfers too large for the shell thickness")
        if c.neck_width - t.clearance < t.min_feature:
            p.append(f"neck width after clearance ({c.neck_width - t.clearance:.2f}) < min_feature ({t.min_feature})")
        if c.head_diameter <= c.neck_width + 1.0:
            p.append("head_diameter must exceed neck_width by > 1 mm for a positive interlock")
        rh = c.head_diameter / 2
        hc = c.depth - rh * c.curvature
        if c.neck_width < c.head_diameter:
            junction = hc - (rh ** 2 - (c.neck_width / 2) ** 2) ** 0.5
            if junction < c.neck_fillet + 0.3:
                p.append(f"connector depth {c.depth} too small: head would merge into the edge "
                         f"(neck length {junction:.2f} < neck_fillet+0.3); increase depth")
        if self.layout.target_pieces < 6:
            p.append("target_pieces must be >= 6")
        if self.layout.assembly_start not in ("top", "bottom"):
            p.append("layout.assembly_start must be 'top' or 'bottom'")
        if not 0.0 <= t.clearance <= 1.0:
            p.append("clearance out of range [0, 1] mm")
        return p


def _merge(dc_obj: Any, data: dict, path: str = "") -> None:
    for k, v in data.items():
        if not hasattr(dc_obj, k):
            raise ValueError(f"unknown configuration key: {path}{k}")
        cur = getattr(dc_obj, k)
        if dc.is_dataclass(cur) and isinstance(v, dict):
            _merge(cur, v, path + k + ".")
        else:
            setattr(dc_obj, k, v)


def load_config(path: str | Path | None = None, overrides: dict | None = None) -> PuzzleConfig:
    cfg = PuzzleConfig()
    if path is not None:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        _merge(cfg, data)
    if overrides:
        _merge(cfg, overrides)
    problems = cfg.validate()
    if problems:
        raise ValueError("invalid configuration:\n  - " + "\n  - ".join(problems))
    return cfg


def parse_override(expr: str) -> dict:
    """'tolerance.clearance=0.25' -> {'tolerance': {'clearance': 0.25}}"""
    key, _, val = expr.partition("=")
    value = yaml.safe_load(val)
    out: dict = {}
    cur = out
    parts = key.strip().split(".")
    for part in parts[:-1]:
        cur = cur.setdefault(part, {})
    cur[parts[-1]] = value
    return out
