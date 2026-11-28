import sys
from pathlib import Path

import cadquery as cq
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import build  # noqa: E402
from cadlib.validate import validate  # noqa: E402
from models import clearance_coupon, l_bracket, tile_stand  # noqa: E402


def _ok(mod, p):
    assert mod.check(p) == []
    rep = validate(mod.build(p), mod.expected_bbox(p), mod.expected_volume(p))
    assert rep.ok, rep.errors


@pytest.mark.parametrize("preset", sorted(x.stem for x in (ROOT / "presets").glob("*.toml")))
def test_presets(preset):
    mod, p, _ = build.load(preset, [])
    _ok(mod, p)


@pytest.mark.parametrize("length", [30, 40, 80])
@pytest.mark.parametrize("thickness", [3.5, 4, 6])
@pytest.mark.parametrize("holes", [0, 1, 2, 3])
def test_l_bracket_sweep(length, thickness, holes):
    p = l_bracket.Params(length=length, height=50, thickness=thickness, holes_per_leg=holes)
    if l_bracket.check(p):
        pytest.skip("ugyldig kombinasjon avvist av check()")
    _ok(l_bracket, p)


def test_l_bracket_countersink_on_inner_faces():
    p = l_bracket.Params()
    s = l_bracket.build(p)
    x = l_bracket._hole_positions(p.length, p)[0]
    R = p.csk_d / 2
    # Like under innerflaten, nær senkekanten: luft. Like over ytterflaten, samme sted: materiale.
    assert not s.isInside(cq.Vector(x + R - 0.3, p.width / 2, p.thickness - 0.1))
    assert s.isInside(cq.Vector(x + R - 0.3, p.width / 2, 0.1))
    z = l_bracket._hole_positions(p.height, p)[0]
    assert not s.isInside(cq.Vector(p.thickness - 0.1, p.width / 2, z + R - 0.3))
    assert s.isInside(cq.Vector(0.1, p.width / 2, z + R - 0.3))


@pytest.mark.parametrize(
    "kw",
    [dict(thickness=2.0), dict(width=9.0), dict(length=15.0), dict(holes_per_leg=6), dict(nozzle=0.6, thickness=3.5)],
)
def test_l_bracket_rejects_bad_params(kw):
    assert l_bracket.check(l_bracket.Params(**kw))


@pytest.mark.parametrize("angle", [60, 65, 70, 75, 80, 85])
@pytest.mark.parametrize("clearance", [0.0, 0.3, 0.6, 1.2])
@pytest.mark.parametrize("lead_in", [0.0, 1.0])
def test_tile_stand_sweep(angle, clearance, lead_in):
    p = tile_stand.Params(angle=angle, clearance=clearance, lead_in=lead_in)
    if tile_stand.check(p):
        assert tile_stand._geom(p)["slot_angle"] > 85
        pytest.skip("avvist av check(): for bratt spor")
    _ok(tile_stand, p)


@pytest.mark.parametrize("clearance", [0.0, 0.6, 1.2])
def test_tile_stand_rests_at_requested_angle(clearance):
    g = tile_stand._geom(tile_stand.Params(angle=70, clearance=clearance))
    assert g["rest_angle"] == pytest.approx(70, abs=1e-6)
    assert g["slot_angle"] >= 70
    off = tile_stand._geom(tile_stand.Params(angle=70, clearance=clearance, compensate_play=False))
    assert off["rest_angle"] <= 70


def test_play_tilt_matches_geometry():
    t, s, L = 8.0, 8.6, 9.0
    d = __import__("math").radians(tile_stand.play_tilt(t, s, L))
    m = __import__("math")
    assert t * m.cos(d) + L * m.tan(d) == pytest.approx(s, abs=1e-9)


def test_tile_stand_slot_leans_back():
    p = tile_stand.Params()
    g = tile_stand._geom(p)
    s = tile_stand.build(p)
    mid = [g["p0"][i] + g["s"] / 2 * g["n"][i] + 2 * g["u"][i] for i in range(2)]
    top_front = (p.width / 2, g["front_top"][0] - 0.2, g["H"] - 0.2)  # fjernet av fasing
    assert not s.isInside(cq.Vector(*top_front))
    assert not s.isInside(cq.Vector(p.width / 2, *mid))  # inne i sporet
    assert g["back_top"][0] > g["p1"][0]  # bakre vegg heller bakover
    assert g["s"] == pytest.approx(p.tile_thickness + p.clearance)


@pytest.mark.parametrize("kw", [dict(angle=30), dict(lead_in=3.0), dict(floor=0.8), dict(slot_depth=12), dict(clearance=-0.1)])
def test_tile_stand_rejects_bad_params(kw):
    assert tile_stand.check(tile_stand.Params(**kw))


def test_coupon_dots_count():
    p = clearance_coupon.Params()
    s = clearance_coupon.build(p)
    H = p.floor + p.slot_depth
    x = p.wall
    for i, c in enumerate(p.clearances):
        cx = x - p.wall / 2
        hits = sum(not s.isInside(cq.Vector(cx, y / 10, H - 0.3)) for y in range(5, 120))
        assert hits == (i + 1) * 11
        x += p.tile_thickness + c + p.wall


def test_cli_override_parsing():
    mod, p, stem = build.load("l_bracket_m4", ["length=60", "holes_per_leg=3"])
    assert p.length == 60.0 and p.holes_per_leg == 3 and isinstance(p.holes_per_leg, int)
    assert stem == "l_bracket_m4__length-60__holes_per_leg-3"
    _, t, _ = build.load("tile_stand", ["compensate_play=false"])
    assert t.compensate_play is False
    _, c, _ = build.load("clearance_coupon", ["clearances=0.1,0.2"])
    assert c.clearances == (0.1, 0.2)
    with pytest.raises(SystemExit):
        build.load("l_bracket_m4", ["lenght=60"])
