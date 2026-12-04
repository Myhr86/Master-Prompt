"""Tester for malene: holder med spor, platestativ og veggoppheng."""
import itertools
import sys
from pathlib import Path

import cadquery as cq
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cadlib.validate import validate  # noqa: E402
from models import plate_stand, slot_holder, tile_stand, wall_hanger  # noqa: E402


def _check_or_skip(mod, p):
    errs = mod.check(p)
    if errs:
        pytest.skip("; ".join(errs))
    rep = validate(mod.build(p), mod.expected_bbox(p), mod.expected_volume(p))
    assert rep.ok, rep.errors


@pytest.mark.parametrize("slots,angle,thick", list(itertools.product([1, 2, 4], [55, 70, 80], [3.0, 8.0])))
def test_slot_holder_sweep(slots, angle, thick):
    _check_or_skip(slot_holder, slot_holder.Params(slots=slots, angle=angle, item_thickness=thick, width=40))


def test_slot_holder_single_matches_tile_stand():
    a = slot_holder._geom(slot_holder.Params())
    b = tile_stand._geom(tile_stand.Params())
    assert a["slot_angle"] == pytest.approx(b["slot_angle"], abs=1e-6)
    assert a["D"] == pytest.approx(b["D"], abs=1e-6)


@pytest.mark.parametrize("round_,angle,size", list(itertools.product([True, False], [60, 75, 85], [120.0, 220.0])))
def test_plate_stand_sweep(round_, angle, size):
    p = plate_stand.Params(plate_round=round_, angle=angle, plate_size=size, support_len=min(60, size * 0.4))
    _check_or_skip(plate_stand, p)


def test_plate_stand_round_cradle_is_curved():
    p = plate_stand.Params()
    s = plate_stand.build(p)
    g = plate_stand._geom(p)
    mid = [g["p0"][i] + g["s"] / 2 * g["n"][i] + 0.5 * g["u"][i] for i in range(2)]
    assert not s.isInside(cq.Vector(p.width / 2, *mid))  # midt i sporet: luft
    assert s.isInside(cq.Vector(0.3, *mid))  # ytterst på siden: vuggen er høyere


def test_plate_stand_rejects_too_wide_cradle():
    assert plate_stand.check(plate_stand.Params(plate_size=100, width=90))


@pytest.mark.parametrize("kh,hooks", list(itertools.product([0, 1, 2, 3], [0, 1, 2])))
def test_wall_hanger_sweep(kh, hooks):
    _check_or_skip(wall_hanger, wall_hanger.Params(keyholes=kh, hooks=hooks, width=90))


def test_wall_hanger_pocket_on_back():
    p = wall_hanger.Params(hooks=0)
    s = wall_hanger.build(p)
    k = wall_hanger._kh(p)
    x, y = k["xs"][0], k["ye"]  # enden av sporet: skruen sitter her
    off = k["Rh"] - 0.3  # utenfor sporet, men innenfor lommen
    assert not s.isInside(cq.Vector(x + off, y, 0.3))  # lomme bak (mot veggen)
    assert s.isInside(cq.Vector(x + off, y, p.thickness - 0.3))  # kant foran holder hodet


@pytest.mark.parametrize("kw", [dict(thickness=3), dict(slot_len=3), dict(hook_lip=30), dict(keyholes=6, width=40)])
def test_wall_hanger_rejects_bad_params(kw):
    assert wall_hanger.check(wall_hanger.Params(**kw))


@pytest.mark.parametrize("rb,rs,rf,lead", [(0, 0, 0, 0), (20, 8, 2, 1), (25, 12, 2.5, 0), (5, 3, 1, 1.5)])
def test_plate_stand_rounding_volume(rb, rs, rf, lead):
    p = plate_stand.Params(plate_round=False, base_corner_r=rb, support_corner_r=rs, front_round=rf, lead_in=lead)
    _check_or_skip(plate_stand, p)


def test_plate_stand_heavy_tile_is_stable():
    # 20x20 cm flis, 8 mm: tyngdepunktet ligger godt innenfor foten
    p = plate_stand.Params(plate_round=False, plate_size=200, plate_thickness=8, clearance=0.6, angle=70)
    assert plate_stand.check(p) == []
    from cadlib.rules import tip_angles
    g = plate_stand._geom(p)
    assert tip_angles(*g["com"], g["D"])[0] >= 10


def test_tile_stand_rejects_large_tile():
    errs = tile_stand.check(tile_stand.Params(tile_height=200))
    assert any("ustabil" in e for e in errs)


def test_plate_stand_rejects_short_base():
    assert any("ustabil" in e for e in plate_stand.check(plate_stand.Params(base_extra=0)))


from models import easel_stand  # noqa: E402


@pytest.mark.parametrize("angle,size,width", list(itertools.product([55, 70, 80], [150.0, 200.0, 300.0], [90.0, 110.0])))
def test_easel_stand_sweep(angle, size, width):
    p = easel_stand.Params(angle=angle, plate_size=size, width=width, support_len=min(85, 0.6 * size))
    _check_or_skip(easel_stand, p)


def test_easel_stand_saves_plastic_vs_plate_stand():
    e = easel_stand.build(easel_stand.Params()).Volume()
    big = plate_stand.Params(plate_round=False, width=100, support_len=90, base_extra=40, support_t=5, front_wall=5,
                             floor=3.5, lip_depth=10, base_corner_r=35, support_corner_r=12, clearance=0.6, angle=70)
    assert e < 0.6 * plate_stand.build(big).Volume()


def test_easel_stand_has_hole_and_flat_bottom():
    p = easel_stand.Params()
    s = easel_stand.build(p)
    g = easel_stand._geom(p)
    c = [g["p1"][i] + p.support_t / 2 * g["n"][i] + g["hole_c"] * g["u"][i] for i in range(2)]
    assert not s.isInside(cq.Vector(p.width / 2, *c))  # midt i hullet: luft
    assert s.BoundingBox().zmin == pytest.approx(0, abs=1e-6)


@pytest.mark.parametrize("kw", [dict(waist=2), dict(base_extra=0, width=40), dict(support_w=200), dict(base_t=0.8)])
def test_easel_stand_rejects_bad_params(kw):
    assert easel_stand.check(easel_stand.Params(**kw))


def test_easel_default_round_hole_is_centered():
    g = easel_stand._geom(easel_stand.Params())
    assert g["hole_c"] == g["arch_c"]  # rundt hull midt i buen, som opprinnelig


def test_easel_teardrop_reduces_overhang_and_keeps_rim():
    p = easel_stand.Params(teardrop=True)
    assert easel_stand._hole_overhang(p) < 45 < easel_stand._hole_overhang(easel_stand.Params())
    s = easel_stand.build(p)
    g = easel_stand._geom(p)
    apex = g["hole_c"] + g["hole_r"] * 2**0.5
    pt = lambda du: [g["p1"][i] + p.support_t / 2 * g["n"][i] + (apex + du) * g["u"][i] for i in range(2)]  # noqa: E731
    assert not s.isInside(cq.Vector(p.width / 2, *pt(-1.0)))  # like under spissen: luft
    assert s.isInside(cq.Vector(p.width / 2, *pt(p.hole_rim - 1.0)))  # kanten over spissen: materiale


def test_easel_without_hole_is_solid_support():
    p = easel_stand.Params(hole=False)
    assert easel_stand.check(p) == []
    s = easel_stand.build(p)
    g = easel_stand._geom(p)
    c = [g["p1"][i] + p.support_t / 2 * g["n"][i] + g["arch_c"] * g["u"][i] for i in range(2)]
    assert s.isInside(cq.Vector(p.width / 2, *c))  # der hullet var: materiale
    assert validate(s, easel_stand.expected_bbox(p), None).ok
    assert s.Volume() > easel_stand.build(easel_stand.Params()).Volume()
