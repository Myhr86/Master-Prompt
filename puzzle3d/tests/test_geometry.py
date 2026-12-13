import math

import numpy as np
import pytest
import shapely

from puzzlegen.config import ShapeConfig, load_config, parse_override
from puzzlegen.surface import Chart, RevolutionSurface
from puzzlegen.topology import check_topology


@pytest.mark.parametrize("shape", ["capsule", "sphere", "ellipsoid", "egg", "rounded_cylinder"])
def test_surface_closest_point_roundtrip(shape):
    sc = ShapeConfig(type=shape, height=120 if shape != "sphere" else 80, diameter=80)
    surf = RevolutionSurface.from_config(sc)
    rng = np.random.default_rng(0)
    s = rng.uniform(0.5, surf.length - 0.5, 200)
    phi = rng.uniform(0, 2 * math.pi, 200)
    P = surf.point(s, phi)
    s2, phi2, sd, _ = surf.closest(P)
    assert np.abs(sd).max() < 1e-6
    assert np.abs(s2 - s).max() < 1e-5


def test_capsule_area_matches_analytic():
    surf = RevolutionSurface.from_config(ShapeConfig(type="capsule", height=150, diameter=90))
    R, L = 45.0, 60.0
    assert surf.total_area == pytest.approx(4 * math.pi * R ** 2 + 2 * math.pi * R * L, rel=1e-4)


def test_offset_lift_is_exact():
    surf = RevolutionSurface.from_config(ShapeConfig())
    ch = Chart(surf, surf.point(60.0, 0.3), surf.normal(60.0, 0.3), [0, 0, 1])
    uv = np.array([[1.0, 2.0], [-5.0, 3.0]])
    for depth in (0.0, 1.2, 2.4):
        Q = ch.lift(uv, depth)
        _, _, sd, _ = surf.closest(Q)
        assert np.allclose(sd, -depth, atol=1e-5)


def test_default_topology(default_puzzle_topology):
    topo = default_puzzle_topology.topo
    assert len(topo.faces) == 48
    check_topology(topo)                      # raises on any inconsistency
    V, E, F = len(topo.vertices), len(topo.edges), len(topo.faces)
    assert V - E + F == 2
    numbers = sorted(f.number for f in topo.faces)
    assert numbers == list(range(1, 49))


@pytest.mark.parametrize("cfg_file", ["sphere_32", "egg_40", "test_small"])
def test_other_topologies(cfg_file):
    from puzzlegen.puzzle import Puzzle
    from pathlib import Path
    p = Puzzle(load_config(Path(__file__).parents[1] / "configs" / f"{cfg_file}.yaml"))
    check_topology(p.topo)
    # every piece must have at least two edges long enough for a connector
    for f in p.topo.faces:
        assert sum(1 for eid, _ in f.loop if p.edges[eid].has_knob) >= 2


def test_connectors_simple_and_complementary(default_puzzle_topology):
    p = default_puzzle_topology
    for ec in p.edges.values():
        line = shapely.LineString(np.c_[ec.u, ec.v])
        assert line.is_simple, f"edge {ec.edge_id} self-intersects"
        if ec.has_knob:
            assert ec.male_face != ec.female_face
    # each piece has at least one knob and one socket
    for f in p.topo.faces:
        roles = [p.edges[eid].male_face == f.id for eid, _ in f.loop if p.edges[eid].has_knob]
        assert any(roles) and not all(roles)


def test_seed_reproducible():
    from puzzlegen.puzzle import Puzzle
    a, b = Puzzle(load_config()), Puzzle(load_config())
    for eid in a.edges:
        # identical up to floating-point summation order (numpy 1.x SIMD paths can differ by ~1e-15)
        p, q = a.edges[eid].pts, b.edges[eid].pts
        assert p.shape == q.shape and np.allclose(p, q, rtol=0, atol=1e-9)
    c = Puzzle(load_config(overrides={"seed": 8}))
    def differs(p, q):
        return p.shape != q.shape or not np.allclose(p, q, rtol=0, atol=1e-3)
    assert any(differs(a.edges[e].pts, c.edges[e].pts) for e in a.edges if a.edges[e].has_knob)


def test_config_overrides_and_validation():
    assert parse_override("tolerance.clearance=0.25") == {"tolerance": {"clearance": 0.25}}
    with pytest.raises(ValueError):
        load_config(overrides={"connector": {"head_diameter": 4.0}})   # no undercut -> rejected
    assert not load_config().validate()
