#!/usr/bin/env python3
"""Lokal nettside for CAD-modellene. Start: `uv run ui/server.py` eller dobbeltklikk Start CAD.

Lytter kun på 127.0.0.1 (din egen maskin). Ingen internett eller AI trengs.
"""
from __future__ import annotations

print("Steg 2/3: Laster CadQuery (kan ta opptil et par minutter første gang etter en oppdatering) …", flush=True)

import dataclasses
import inspect
import json
import re
import socket
import sys
import threading
import typing
import webbrowser
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui"
OUT = ROOT / "out" / "ui"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(UI))

import ai  # noqa: E402
import build  # noqa: E402

_LOCK = threading.Lock()  # CadQuery/OCCT bygger én modell om gangen
_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_\-]{0,60}$")
_COMMENT_RE = re.compile(r"^\s+(\w+)\s*:[^=]+=[^#]*#\s*(.+)$")


def _kind(tp) -> str:
    if typing.get_origin(tp) is tuple:
        return "list"
    return {bool: "bool", int: "int"}.get(tp, "float")


def _unit(name: str, kind: str) -> str:
    if "angle" in name:
        return "°"
    return "mm" if kind in ("float", "list") else ""


def model_info(name: str) -> dict:
    mod, p = build.make(name, {})
    hints = typing.get_type_hints(mod.Params)
    comments = {}
    for line in inspect.getsource(mod.Params).splitlines():
        m = _COMMENT_RE.match(line)
        if m:
            comments[m.group(1)] = m.group(2).strip()
    labels = getattr(mod, "LABELS", {})
    advanced = getattr(mod, "ADVANCED", set()) | {"nozzle", "wall_lines"}
    fields = []
    for f in dataclasses.fields(p):
        kind = _kind(hints[f.name])
        val = getattr(p, f.name)
        fields.append({
            "name": f.name, "kind": kind, "default": list(val) if kind == "list" else val,
            "label": labels.get(f.name, f.name.replace("_", " ").capitalize()),
            "unit": _unit(f.name, kind), "help": comments.get(f.name, ""), "advanced": f.name in advanced,
        })
    doc = (mod.__doc__ or "").strip().split("\n\n")
    return {"name": name, "title": getattr(mod, "TITLE", name), "summary": doc[0].replace("\n", " "),
            "details": "\n\n".join(doc[1:]).strip(), "fields": fields}


def catalog() -> dict:
    models = sorted(p.stem for p in (ROOT / "models").glob("*.py") if not p.stem.startswith("_"))
    presets = []
    for f in sorted(build.PRESETS.glob("*.toml")):
        model, values = build.resolve(f.stem)
        presets.append({"name": f.stem, "model": model, "params": values})
    return {"models": [model_info(m) for m in models], "presets": presets}


def _toml_value(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_toml_value(x) for x in v) + "]"
    if isinstance(v, (int, float)):
        return repr(v)
    return json.dumps(str(v), ensure_ascii=False)


def save_preset(name: str, model: str, values: dict) -> dict:
    if not _NAME_RE.match(name):
        raise ValueError("navnet kan bare inneholde små bokstaver, tall, _ og -")
    mod, p = build.make(model, values)  # validerer navn og typer
    errs = mod.check(p)
    if errs:
        raise ValueError("kan ikke lagre ugyldige mål: " + "; ".join(errs))
    lines = ["# Lagret fra CAD-nettsiden", f'model = "{model}"', "", "[params]"]
    lines += [f"{f.name} = {_toml_value(getattr(p, f.name))}" for f in dataclasses.fields(p)]
    (build.PRESETS / f"{name}.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"ok": True, "name": name}


def run_build(model: str, values: dict) -> dict:
    try:
        mod, p = build.make(model, values)
    except ValueError as ex:
        return {"ok": False, "errors": [str(ex)]}
    with _LOCK:
        r = build.build_one(mod, p, f"{model}_ui", OUT)
    r["files"] = [f"/out/{n}" for n in r["files"]]
    return r


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(UI), **kw)

    def log_message(self, *a):  # hold terminalen ren
        pass

    def _json(self, obj, status=HTTPStatus.OK):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/catalog":
            return self._json(catalog())
        if path == "/api/ai/status":
            return self._json(ai.status())
        if path.startswith("/api/ai/job/"):
            try:
                return self._json(ai.get(path.rsplit("/", 1)[1]))
            except KeyError:
                return self.send_error(HTTPStatus.NOT_FOUND)
        if path.startswith("/out/"):
            f = (OUT / unquote(path[5:])).resolve()
            if f.parent != OUT.resolve() or not f.is_file():
                return self.send_error(HTTPStatus.NOT_FOUND)
            data = f.read_bytes()
            ctype = {".stl": "model/stl", ".step": "application/step", ".svg": "image/svg+xml"}.get(
                f.suffix, "application/octet-stream")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        return super().do_GET()

    def do_POST(self):
        path = urlparse(self.path).path
        if self.headers.get("Origin") not in (None, f"http://{self.headers.get('Host')}"):
            return self._json({"ok": False, "errors": ["fremmed opprinnelse"]}, HTTPStatus.FORBIDDEN)
        try:
            n = int(self.headers.get("Content-Length", "0"))
            req = json.loads(self.rfile.read(min(n, 100_000)) or b"{}")
            if path == "/api/build":
                return self._json(run_build(req["model"], req.get("params", {})))
            if path == "/api/preset":
                return self._json(save_preset(req["name"], req["model"], req.get("params", {})))
            if path == "/api/ai/plan":
                return self._json(ai.start_plan(str(req["description"])[:4000]))
            if path == "/api/ai/build":
                answers = {str(k)[:60]: str(v)[:200] for k, v in dict(req.get("answers", {})).items()}
                return self._json(ai.start_build(str(req["name"]), str(req.get("title", ""))[:120],
                                                 str(req["description"])[:4000], answers,
                                                 [str(a)[:300] for a in req.get("assumptions", [])][:20]))
            if path == "/api/ai/cancel":
                return self._json(ai.cancel(str(req["id"])))
            if path == "/api/ai/discard":
                return self._json(ai.discard(str(req["name"])))
        except (KeyError, ValueError, TypeError, json.JSONDecodeError) as ex:
            return self._json({"ok": False, "errors": [str(ex)]}, HTTPStatus.BAD_REQUEST)
        self.send_error(HTTPStatus.NOT_FOUND)


def make_server(port: int = 8765) -> ThreadingHTTPServer:
    for p in [port, *range(port + 1, port + 20), 0]:
        try:
            return ThreadingHTTPServer(("127.0.0.1", p), Handler)
        except OSError:
            continue
    raise SystemExit("fant ingen ledig port")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    print("Steg 3/3: Starter nettsiden …", flush=True)
    srv = make_server()
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    print(f"CAD-nettsiden kjører på {url}  (lukk dette vinduet eller trykk Ctrl+C for å stoppe)", flush=True)
    if "--no-browser" not in sys.argv:
        threading.Timer(0.5, webbrowser.open, args=(url,)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
