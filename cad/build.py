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
from cadlib.rules import filament  # noqa: E402
from cadlib.validate import validate  # noqa: E402

PRESETS = ROOT / "presets"
_MTIMES: dict[str, float] = {}


def _convert(tp, v):
    if typing.get_origin(tp) is tuple:
        if isinstance(v, str):
            v = [x for x in v.split(",") if x.strip()]
        return tuple(float(x) for x in v)
    if tp is bool:
        return str(v).lower() in ("1", "true", "yes", "ja") if isinstance(v, str) else bool(v)
    return tp(v)


def resolve(target: str) -> tuple[str, dict]:
    """Preset-navn eller modellnavn -> (modellnavn, parameterverdier fra preset)."""
    preset = PRESETS / f"{target}.toml"
    if preset.exists():
        data = tomllib.loads(preset.read_text(encoding="utf-8"))
        return data["model"], dict(data.get("params", {}))
    return target, {}


def make(model_name: str, values: dict):
    """Bygg Params fra (delvis) ordbok. Kaster ValueError ved ukjente/ugyldige verdier."""
    if not (ROOT / "models" / f"{model_name}.py").exists():
        raise ValueError(f"ukjent modell eller preset: {model_name}")
    mod = importlib.import_module(f"models.{model_name}")
    mtime = (ROOT / "models" / f"{model_name}.py").stat().st_mtime
    if _MTIMES.setdefault(model_name, mtime) != mtime:  # filen er endret: last på nytt
        mod = importlib.reload(mod)
        _MTIMES[model_name] = mtime
    hints = typing.get_type_hints(mod.Params)
    unknown = set(values) - set(hints)
    if unknown:
        raise ValueError(f"ukjente parametere for {model_name}: {', '.join(sorted(unknown))}")
    try:
        return mod, mod.Params(**{k: _convert(hints[k], v) for k, v in values.items()})
    except (TypeError, ValueError) as ex:
        raise ValueError(f"ugyldig verdi: {ex}") from None


def load(target: str, overrides: list[str]):
    model_name, values = resolve(target)
    for o in overrides:
        k, _, v = o.partition("=")
        values[k.strip()] = v.strip()
    try:
        mod, params = make(model_name, values)
    except ValueError as ex:
        raise SystemExit(f"FEIL {ex}") from None
    stem = target + "".join(f"__{o.replace('=', '-')}" for o in overrides)
    return mod, params, stem


def build_one(mod, p, stem: str, out: Path) -> dict:
    """Sjekk, bygg, valider og eksporter. Returnerer resultat som ordbok."""
    res = {"ok": False, "stem": stem, "errors": [], "bbox": None, "volume": None, "info": {}, "files": []}
    res["errors"] = mod.check(p)
    if res["errors"]:
        return res
    shape = mod.build(p)
    rep = validate(shape, mod.expected_bbox(p), mod.expected_volume(p))
    res.update(bbox=list(rep.bbox), volume=rep.volume, errors=rep.errors,
               info=mod.info(p) if hasattr(mod, "info") else {}, filament=filament(rep.volume))
    if rep.ok:
        files = export_all(shape, out / stem, getattr(mod, "VIEWS", ("iso",)))
        res.update(ok=True, files=[f.name for f in files])
    return res


def run(target: str, overrides: list[str], out: Path) -> bool:
    mod, p, stem = load(target, overrides)
    r = build_one(mod, p, stem, out)
    if r["bbox"] is None:
        print(f"FEIL {stem}: " + "; ".join(r["errors"]))
        return False
    bx, by, bz = r["bbox"]
    extra = "".join(f" {k.replace(' ', '_')}={v.replace(' ', '')}" for k, v in r["info"].items())
    pla = f" pla<={r['filament']['m']:.2f}m/{r['filament']['g']:.1f}g"
    line = f"{'OK  ' if r['ok'] else 'FEIL'} {stem} bbox={bx:.2f}x{by:.2f}x{bz:.2f}mm vol={r['volume'] / 1000:.2f}cm3{pla}{extra}"
    print(line + (f" -> {out.name}/{stem}.{{step,stl,svg}}" if r["ok"] else " | " + "; ".join(r["errors"])))
    return r["ok"]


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
