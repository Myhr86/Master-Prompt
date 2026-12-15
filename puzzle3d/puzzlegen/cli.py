"""Command line interface.

    python -m puzzlegen generate    [--config cfg.yaml] [--out DIR] [--set key=value ...]
    python -m puzzlegen calibration [...]      # calibration set only
    python -m puzzlegen stand       [...]      # display stand only
    python -m puzzlegen validate    [...]      # build + validate, no export
    python -m puzzlegen viewer      [...]      # build + interactive HTML viewer only
    python -m puzzlegen info        [...]      # layout / tolerance summary, no meshing
"""
from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

from .config import load_config, parse_override


def _merge(a: dict, b: dict):
    for k, v in b.items():
        if isinstance(v, dict) and isinstance(a.get(k), dict):
            _merge(a[k], v)
        else:
            a[k] = v


def _load(args):
    ov: dict = {}
    for s in args.set or []:
        _merge(ov, parse_override(s))
    if args.seed is not None:
        ov["seed"] = args.seed
    try:
        return load_config(args.config, ov)
    except (ValueError, TypeError, KeyError) as e:
        print(f"config error: {e}", file=sys.stderr)
        sys.exit(2)


def _out(args, cfg) -> Path:
    return Path(args.out) if args.out else Path("output") / cfg.name


def cmd_info(args):
    from .puzzle import Puzzle
    from .tolerances import budget
    cfg = _load(args)
    p = Puzzle(cfg)
    print(p.topo.summary())
    print("row axis tilt [deg]:", {k: round(v, 1) for k, v in getattr(p.topo, "row_tilt_deg", {}).items()})
    print("edges with knobs:", sum(1 for e in p.edges.values() if e.has_knob), "/", len(p.edges))
    print(budget(cfg))


def _build(cfg, log):
    from .puzzle import Puzzle
    t = time.time()
    p = Puzzle(cfg)
    log(f"layout: {p.topo.summary()}")
    p.build()
    log(f"built {len(p.pieces)} pieces in {time.time() - t:.1f}s ({len(p.repairs)} connector repairs)")
    return p


def cmd_generate(args, only=None):
    from . import validate as V
    from .assembly import sequence_presets, write_assembly_md
    from .calibration import build_calibration
    from .export import export_all
    from .stand import build_stand
    from . import visualize as viz

    cfg = _load(args)
    out = _out(args, cfg)
    out.mkdir(parents=True, exist_ok=True)
    log = print
    t0 = time.time()
    puzzle = _build(cfg, log)
    stand = build_stand(puzzle) if only in (None, "stand") else None
    coupons = build_calibration(puzzle) if only in (None, "calibration") else None
    if coupons is not None:
        log(f"calibration: {len(coupons)} coupons")

    rep = V.Report()
    if only is None:
        vc = cfg.validation
        if args.fast:
            vc.self_intersection = vc.insertion_sweep = vc.locking = False
        log("validating puzzle ...")
        V.validate_puzzle(puzzle, rep, log=log)
    if stand is not None:
        V.validate_stand(puzzle, stand, rep)
    if coupons is not None:
        V.validate_calibration(puzzle, coupons, rep)
    rep.meta["generation_time_s"] = round(time.time() - t0, 1)
    rep.to_json(out / "validation_report.json")
    rep.to_markdown(out / "validation_report.md", f"Validation report — {cfg.name}")
    log(f"validation: {rep.counts()} -> {'PASS' if rep.ok else 'FAIL'}")
    if not rep.ok:
        for c in rep.failed[:20]:
            log(f"  FAIL {c.name} [{c.scope}] value={c.value} limit={c.limit} {c.detail}")
        if cfg.validation.strict and not args.force:
            log(f"strict mode: geometry NOT exported (see {out / 'validation_report.md'}); use --force to override")
            return 1

    if only == "stand":
        (out / "stand").mkdir(exist_ok=True)
        stand.mesh_print.export(out / "stand" / "stand_print.stl")
        stand.mesh_assembled.export(out / "stand" / "stand_assembled.stl")
        log(f"stand written to {out / 'stand'}")
        return 0
    if only == "calibration":
        from .export import oriented, pack_plates, write_plate_3mf
        import trimesh
        cd = out / "calibration"
        cd.mkdir(exist_ok=True)
        items = []
        for cp in coupons:
            om = oriented(cp.mesh, cp.axis, cp.hint)
            om.export(cd / f"{cp.name}.stl")
            items.append((cp.name, om))
        for i, pl in enumerate(pack_plates(items, tuple(cfg.export.bed_size), cfg.export.plate_spacing), 1):
            write_plate_3mf(pl, cd / f"calibration_plate_{i:02d}.3mf")
            trimesh.util.concatenate([m for _, m in pl]).export(cd / f"calibration_plate_{i:02d}.stl")
        log(f"calibration set written to {cd}")
        return 0

    meta = export_all(puzzle, out, stand, coupons, log_fn=log)
    images = {}
    if cfg.export.viewer:
        html = viz.write_viewer(puzzle, out / "viewer.html", stand.mesh_assembled if stand else None)
        log(f"viewer: {html}")
        if cfg.export.renders and not args.no_renders:
            try:
                rd = out / "renders"
                viz.render_presets(html, rd, n_pieces=len(puzzle.pieces))
                seq = sequence_presets(puzzle)
                viz.render_presets(html, rd / "steps", presets=seq)
                for p in seq:
                    images[p["name"]] = f"renders/steps/{p['name']}.png"
                log(f"renders: {rd}")
            except Exception as e:  # noqa: BLE001
                log(f"renders skipped: {e}")
    try:
        viz.assembly_map(puzzle, out / "assembly_map.png")
        images["assembly_map"] = "assembly_map.png"
        viz.connector_detail(puzzle, out / "connector_detail.png")
        viz.wall_profile_detail(puzzle, out / "wall_profile_detail.png")
    except Exception as e:  # noqa: BLE001
        log(f"diagrams skipped: {e}")
    write_assembly_md(puzzle, out / "ASSEMBLY.md", rep, images, stand)
    log(f"done in {time.time() - t0:.0f}s -> {out}  (final piece #{meta['final_piece']})")
    log("NOTE: physical fit and durability are UNVERIFIED until printed and tested.")
    return 0 if rep.ok else 1


def cmd_viewer(args):
    from .stand import build_stand
    from . import visualize as viz
    cfg = _load(args)
    out = _out(args, cfg)
    p = _build(cfg, print)
    st = build_stand(p)
    html = viz.write_viewer(p, out / "viewer.html", st.mesh_assembled)
    print(f"viewer: {html}")
    return 0


def _safe_console():
    """Windows consoles often use a legacy code page; replace unencodable characters instead of crashing."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass


def main(argv=None):
    _safe_console()
    ap = argparse.ArgumentParser(prog="puzzlegen", description="Parametric curved interlocking 3D jigsaw puzzles")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("generate", "calibration", "stand", "validate", "viewer", "info"):
        sp = sub.add_parser(name)
        sp.add_argument("--config", "-c", help="YAML config file (defaults are used for missing keys)")
        sp.add_argument("--out", "-o", help="output directory (default output/<name>)")
        sp.add_argument("--set", "-s", action="append", metavar="KEY=VALUE",
                        help="override a config value, e.g. --set tolerance.clearance=0.25 (repeatable)")
        sp.add_argument("--seed", type=int, help="random seed (same config + seed = same puzzle)")
        sp.add_argument("--fast", action="store_true", help="skip the slow validation passes")
        sp.add_argument("--force", action="store_true", help="export even if validation fails")
        sp.add_argument("--no-renders", action="store_true", help="skip PNG renders (needs node + playwright)")
        sp.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING, format="%(message)s")
    if args.cmd == "info":
        return cmd_info(args)
    if args.cmd == "viewer":
        return cmd_viewer(args)
    if args.cmd == "validate":
        from . import validate as V
        cfg = _load(args)
        out = _out(args, cfg)
        out.mkdir(parents=True, exist_ok=True)
        p = _build(cfg, print)
        rep = V.validate_puzzle(p, log=print)
        rep.to_json(out / "validation_report.json")
        rep.to_markdown(out / "validation_report.md", f"Validation report — {cfg.name}")
        print(rep.counts(), "PASS" if rep.ok else "FAIL")
        return 0 if rep.ok else 1
    return cmd_generate(args, only=None if args.cmd == "generate" else args.cmd)


if __name__ == "__main__":
    sys.exit(main())
