import json
import sys
import threading
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ui"))
import server  # noqa: E402


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    server.OUT = tmp_path_factory.mktemp("ui_out")
    srv = server.make_server(0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def _post(url, body):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return json.load(e)


def test_catalog_lists_models_and_presets(base):
    c = json.load(urllib.request.urlopen(base + "/api/catalog"))
    names = {m["name"] for m in c["models"]}
    assert {"l_bracket", "tile_stand", "clearance_coupon"} <= names
    assert any(p["name"] == "flisstativ_liten_20mm" for p in c["presets"])
    f = next(f for m in c["models"] if m["name"] == "tile_stand" for f in m["fields"] if f["name"] == "angle")
    assert f["unit"] == "°" and f["label"]


def test_build_ok_and_download(base):
    r = _post(base + "/api/build", {"model": "tile_stand", "params": {"clearance": "0.6"}})
    assert r["ok"], r
    stl = next(f for f in r["files"] if f.endswith(".stl"))
    data = urllib.request.urlopen(base + stl).read()
    assert len(data) > 1000


def test_build_reports_errors(base):
    r = _post(base + "/api/build", {"model": "l_bracket", "params": {"thickness": 2}})
    assert not r["ok"] and r["errors"]
    r = _post(base + "/api/build", {"model": "nope", "params": {}})
    assert not r["ok"]


def test_out_path_traversal_blocked(base):
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(base + "/out/..%2F..%2Fpyproject.toml")


def test_save_preset_validates_name(base, monkeypatch, tmp_path):
    monkeypatch.setattr(server.build, "PRESETS", tmp_path)
    assert not _post(base + "/api/preset", {"name": "../x", "model": "l_bracket", "params": {}})["ok"]
    r = _post(base + "/api/preset", {"name": "test_brakett", "model": "l_bracket", "params": {"length": 55}})
    assert r["ok"]
    assert 'model = "l_bracket"' in (tmp_path / "test_brakett.toml").read_text()
    assert "length = 55.0" in (tmp_path / "test_brakett.toml").read_text()
