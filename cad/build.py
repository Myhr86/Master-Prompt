#!/usr/bin/env python3
"""Bygg og valider CAD-modeller. Skriver én linje per modell.

  uv run build.py l_bracket_m4                  # preset fra presets/
  uv run build.py l_bracket_m4 --set length=60  # overstyr parametere
  uv run build.py tile_stand --set angle=75     # modellnavn uten preset gir standardverdier
  uv run build.py all                           # alle presets
  uv run build.py tile_stand --params           # vis parametere
"""
from __future__ import annotations

import argparse
import dataclasses
import importlib
import sys
import tomllib
import typing
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from cadlib.export import export_all  # noqa: E402
from cadlib.validate import validate  # noqa: E402

PRESETS = ROOT / "presets"


def _convert(tp, v):
    if typing.get_origin(tp) is tuple:
        if isinstance(v, str):
            v = [x for x in v.split(",") if x.strip()]
        return tuple(float(x) for x in v)
    if tp is bool:
        return str(v).lower() in ("1", "true", "yes", "ja") if isinstance(v, str) else bool(v)
    return tp(v)


def load(target: str, overrides: list[str]):
    preset = PRESETS / f"{target}.toml"
    if preset.exists():
        data = tomllib.loads(preset.read_text())
        model_name, values = data["model"], dict(data.get("params", {}))
    else:
        model_name, values = target, {}
    mod = importlib.import_module(f"models.{model_name}")
    hints = typing.get_type_hints(mod.Params)
    for o in overrides:
        k, _, v = o.partition("=")
        values[k.strip()] = v.strip()
    unknown = set(values) - set(hints)
    if unknown:
        raise SystemExit(f"FEIL ukjente parametere for {model_name}: {', '.join(sorted(unknown))}")
    params = mod.Params(**{k: _convert(hints[k], v) for k, v in values.items()})
    stem = target + "".join(f"__{o.replace('=', '-')}" for o in overrides)
    return mod, params, stem


def run(target: str, overrides: list[str], out: Path) -> bool:
    mod, p, stem = load(target, overrides)
    errs = mod.check(p)
    if errs:
        print(f"FEIL {stem}: " + "; ".join(errs))
        return False
    shape = mod.build(p)
    rep = validate(shape, mod.expected_bbox(p), mod.expected_volume(p))
    bx, by, bz = rep.bbox
    head = "OK  " if rep.ok else "FEIL"
    extra = f" {mod.info(p)}" if hasattr(mod, "info") else ""
    line = f"{head} {stem} bbox={bx:.2f}x{by:.2f}x{bz:.2f}mm vol={rep.volume / 1000:.2f}cm3{extra}"
    if not rep.ok:
        print(line + " | " + "; ".join(rep.errors))
        return False
    export_all(shape, out / stem, getattr(mod, "VIEWS", ("iso",)))
    print(f"{line} -> {out.name}/{stem}.{{step,stl,svg}}")
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", help="preset-navn, modellnavn eller 'all'")
    ap.add_argument("--set", action="append", default=[], metavar="K=V")
    ap.add_argument("--out", type=Path, default=ROOT / "out")
    ap.add_argument("--params", action="store_true", help="vis parametere og avslutt")
    a = ap.parse_args()
    if a.params:
        _, p, _ = load(a.target, a.set)
        print(" ".join(f"{f.name}={getattr(p, f.name)}" for f in dataclasses.fields(p)))
        return 0
    a.out.mkdir(parents=True, exist_ok=True)
    targets = sorted(x.stem for x in PRESETS.glob("*.toml")) if a.target == "all" else [a.target]
    ok = all([run(t, a.set if a.target != "all" else [], a.out) for t in targets])
    write_gallery(a.out)
    return 0 if ok else 1


def write_gallery(out: Path) -> None:
    """out/index.html: alle SVG-forhåndsvisninger på én side. Åpnes i nettleseren."""
    cards = "".join(
        f'<figure><img src="{f.name}"><figcaption>{f.name}</figcaption></figure>'
        for f in sorted(out.glob("*.svg"))
    )
    (out / "index.html").write_text(
        "<!doctype html><meta charset=utf-8><title>CAD-forhåndsvisning</title>"
        "<style>body{font:14px sans-serif;margin:16px;background:#fff;display:flex;flex-wrap:wrap;gap:16px}"
        "figure{margin:0;border:1px solid #ddd;padding:8px}img{width:420px;max-width:90vw}</style>" + cards
    )


if __name__ == "__main__":
    sys.exit(main())
