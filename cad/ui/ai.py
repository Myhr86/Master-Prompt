"""Veiviser for nye modeller: kaller Claude Code (`claude -p`) på brukerens PC.

AI brukes bare her, når en ny modell lages. Bruker brukerens eget Claude-abonnement
via Claude Code, ikke API-nøkler. Claude får bare skrive i models/, presets/ og tests/,
og bare kjøre `uv run build.py` / `uv run pytest`.

Kommandoen kan overstyres med miljøvariabelen CAD_CLAUDE_CMD, modellen med CAD_CLAUDE_MODEL.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME_RE = re.compile(r"^[a-z][a-z0-9_]{2,40}$")
ALLOWED_DIRS = ("models/", "presets/", "tests/")
SKIP_DIRS = {".venv", "out", "__pycache__", ".pytest_cache"}
TIMEOUT_S = 15 * 60

_jobs: dict[str, dict] = {}
_busy = threading.Lock()


def claude_cmd() -> str | None:
    return shutil.which(os.environ.get("CAD_CLAUDE_CMD", "claude"))


def status() -> dict:
    cmd = claude_cmd()
    return {"available": bool(cmd), "busy": _busy.locked(),
            "help": None if cmd else "Fant ikke Claude Code (kommandoen «claude»). Installer fra "
                                     "https://claude.com/claude-code og logg inn én gang i terminalen."}


def existing_models() -> list[tuple[str, str]]:
    out = []
    for f in sorted((ROOT / "models").glob("*.py")):
        if f.stem.startswith("_"):
            continue
        m = re.search(r'^TITLE = "(.+)"', f.read_text(encoding="utf-8"), re.M)
        doc = re.search(r'^"""(.+?)$', f.read_text(encoding="utf-8"), re.M)
        out.append((f.stem, f"{m.group(1) if m else f.stem}: {doc.group(1) if doc else ''}"))
    return out


# ---------- prompter ----------

def plan_prompt(description: str) -> str:
    models = "\n".join(f"- {n} ({t})" for n, t in existing_models())
    return f"""Du planlegger en ny parametrisk CadQuery-modell for 3D-printing (FDM, dyse 0,4 mm).
Ikke bruk verktøy. Svar KUN med ett JSON-objekt, uten forklaring rundt.

Brukerens ønske:
\"\"\"{description}\"\"\"

Eksisterende modeller (foreslå heller en av disse hvis den dekker behovet):
{models}

JSON-format:
{{
  "use_existing": null eller "modellnavn" hvis en eksisterende modell dekker behovet,
  "model_name": "snake_case_ascii, 3-40 tegn, ikke et eksisterende navn",
  "title": "kort norsk tittel",
  "summary": "1-2 setninger på norsk: hva som lages og hvordan det printes",
  "questions": [
    {{"name": "param_navn_snake_case", "label": "norsk ledetekst", "unit": "mm|°|stk|",
      "why": "kort hvorfor", "critical": true/false, "suggested": tall eller null}}
  ],
  "assumptions": ["korte norske punkter om designvalg du gjør"]
}}

Regler:
- Kritiske mål (størrelsen på brukerens gjenstand, skruer, passform) skal være spørsmål med
  "critical": true og "suggested": null, med mindre brukeren allerede har oppgitt dem (bruk da verdien).
- Designvalg (veggtykkelse, vinkler, marginer) kan ha forslag.
- Maks 8 spørsmål. Ikke spør om dysestørrelse.
"""


def build_prompt(name: str, title: str, description: str, answers: dict, assumptions: list, example: str) -> str:
    dims = "\n".join(f"- {k} = {v}" for k, v in answers.items()) or "- (ingen)"
    assum = "\n".join(f"- {a}" for a in assumptions) or "- (ingen)"
    return f"""Lag en ny parametrisk modell i dette CadQuery-prosjektet. Følg CLAUDE.md.

Navn: {name}   Tittel: {title}
Brukerens ønske:
\"\"\"{description}\"\"\"

Mål fra brukeren (bruk som standardverdier i Params; kritiske mål skal ikke endres):
{dims}

Godkjente antakelser:
{assum}

Gjør dette:
1. Les models/{example}.py som mønster (bare den, pluss cadlib/rules.py ved behov).
2. Skriv models/{name}.py med TITLE, LABELS (norsk), ADVANCED, VIEWS, Params (dataclass med
   kommentar per felt), check(p) -> list[str] (min. vegg = min_wall(nozzle, wall_lines), geometriske
   grenser), build(p) -> cq.Shape (én solid, printbar uten support; printeretning i docstring),
   expected_bbox(p), expected_volume(p) (analytisk; returner None bare hvis det er urimelig komplisert)
   og info(p) -> dict med nyttige norske nøkkeltall.
3. Skriv presets/{name}.toml med brukerens mål, og tests/test_{name}.py (preset bygger og validerer,
   en liten parameter-sweep, check avviser åpenbart ugyldige mål).
4. Kjør `uv run -q build.py {name}` og `uv run -q pytest tests/test_{name}.py` og rett til begge er grønne.

Ikke endre andre filer. Ikke les out/ eller ui/vendor/. Ingen lange forklaringer.
Avslutt med nøyaktig én linje: «OK» eller «FEIL: <kort grunn>».
"""


def _settings_file() -> Path:
    rules = {
        "permissions": {
            "defaultMode": "dontAsk",
            "allow": [
                "Read(./**)", "Glob", "Grep",
                *(f"Edit(./{d}**)" for d in ALLOWED_DIRS),
                "Bash(uv run -q build.py:*)", "Bash(uv run build.py:*)",
                "Bash(uv run -q pytest:*)", "Bash(uv run pytest:*)",
            ],
            "deny": ["Read(./out/**)", "Read(./ui/vendor/**)", "Read(./.venv/**)", "WebFetch", "WebSearch"],
        }
    }
    f = ROOT / "out" / "claude-wizard-settings.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(rules, indent=1), encoding="utf-8")
    return f


def _base_cmd() -> list[str]:
    cmd = [claude_cmd(), "-p", "--no-session-persistence"]
    if os.environ.get("CAD_CLAUDE_MODEL"):
        cmd += ["--model", os.environ["CAD_CLAUDE_MODEL"]]
    return cmd


# ---------- filkontroll ----------

def snapshot() -> dict[str, str]:
    out = {}
    for f in ROOT.rglob("*"):
        rel = f.relative_to(ROOT)
        if f.is_file() and not (set(rel.parts) & SKIP_DIRS):
            out[rel.as_posix()] = hashlib.sha1(f.read_bytes()).hexdigest()
    return out


def diff(before: dict, after: dict) -> dict:
    changed = sorted(k for k in after if before.get(k) != after[k])
    deleted = sorted(k for k in before if k not in after)
    outside = [k for k in changed + deleted if not k.startswith(ALLOWED_DIRS)]
    return {"changed": changed, "deleted": deleted, "outside": outside}


# ---------- jobber ----------

def _describe_tool(name: str, inp: dict) -> str | None:
    path = inp.get("file_path") or inp.get("path") or inp.get("pattern") or ""
    if path:
        try:
            path = Path(path).resolve().relative_to(ROOT).as_posix()
        except ValueError:
            pass
    return {"Read": f"Leser {path}", "Write": f"Skriver {path}", "Edit": f"Endrer {path}",
            "Glob": f"Leter etter {path}", "Grep": "Søker i koden",
            "Bash": f"Kjører {inp.get('command', '')[:80]}"}.get(name, name)


def _run(job: dict, cmd: list[str], prompt: str) -> str:
    job["log"].append("Starter Claude Code …")
    kw = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    proc = subprocess.Popen(cmd, cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", **kw)
    job["proc"] = proc
    timer = threading.Timer(TIMEOUT_S, proc.kill)
    timer.start()
    proc.stdin.write(prompt)
    proc.stdin.close()
    result, raw_tail = "", []
    for line in proc.stdout:
        line = line.strip()
        if not line:
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            raw_tail = (raw_tail + [line])[-5:]
            continue
        if ev.get("type") == "assistant":
            for c in ev.get("message", {}).get("content", []):
                if c.get("type") == "tool_use":
                    msg = _describe_tool(c.get("name", ""), c.get("input", {}))
                    if msg:
                        job["log"].append(msg)
        elif ev.get("type") == "result" or "result" in ev:
            result = ev.get("result", "") or ""
            if ev.get("is_error"):
                raise RuntimeError(result or "Claude Code avsluttet med feil")
    proc.wait()
    timer.cancel()
    if proc.returncode and not result:
        raise RuntimeError("Claude Code feilet: " + " ".join(raw_tail)[-400:])
    return result


def _parse_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("fikk ikke JSON fra Claude: " + text[:200])
    return json.loads(m.group(0))


def _start(kind: str, target) -> dict:
    if not claude_cmd():
        raise ValueError(status()["help"])
    if not _busy.acquire(blocking=False):
        raise ValueError("en annen jobb kjører allerede")
    job = {"id": uuid.uuid4().hex[:12], "kind": kind, "state": "running", "log": [], "result": None,
           "error": None, "started": time.time()}
    _jobs[job["id"]] = job

    def wrapper():
        try:
            job["result"] = target(job)
            job["state"] = "done"
        except Exception as ex:  # noqa: BLE001 - vises til brukeren
            job["state"], job["error"] = "error", str(ex)
        finally:
            job.pop("proc", None)
            _busy.release()

    threading.Thread(target=wrapper, daemon=True).start()
    return public(job)


def start_plan(description: str) -> dict:
    description = description.strip()
    if len(description) < 10:
        raise ValueError("beskriv hva du trenger med litt flere ord")

    def work(job):
        text = _run(job, _base_cmd() + ["--output-format", "json", "--tools", ""], plan_prompt(description))
        plan = _parse_json(text)
        if plan.get("use_existing") and not (ROOT / "models" / f"{plan['use_existing']}.py").exists():
            plan["use_existing"] = None
        job["log"].append("Forslag klart.")
        return plan

    return _start("plan", work)


def start_build(name: str, title: str, description: str, answers: dict, assumptions: list) -> dict:
    if not NAME_RE.match(name or ""):
        raise ValueError("modellnavnet må være snake_case (a-z, 0-9, _), 3-40 tegn")
    if (ROOT / "models" / f"{name}.py").exists():
        raise ValueError(f"modellen {name} finnes allerede; velg et annet navn")
    example = "wall_hanger"

    def work(job):
        before = snapshot()
        cmd = _base_cmd() + ["--output-format", "stream-json", "--verbose",
                             "--tools", "Read,Glob,Grep,Edit,Write,Bash",
                             "--settings", str(_settings_file())]
        text = _run(job, cmd, build_prompt(name, title, description, answers, assumptions, example))
        files = diff(before, snapshot())
        job["log"].append("Kontrollerer resultatet …")
        verified = verify(name)
        return {"name": name, "claude": text.strip().splitlines()[-1] if text.strip() else "", "files": files,
                **verified}

    return _start("build", work)


def verify(name: str) -> dict:
    """Uavhengig kontroll: preset bygger og validerer, og modellens tester består."""
    if not (ROOT / "models" / f"{name}.py").exists():
        return {"ok": False, "errors": ["modellfilen ble ikke laget"]}
    run = lambda args: subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True,  # noqa: E731
                                      encoding="utf-8", errors="replace", timeout=600)
    target = name
    b = run(["build.py", target])
    errors = [] if b.returncode == 0 else [(b.stdout + b.stderr).strip()[-500:]]
    test = ROOT / "tests" / f"test_{name}.py"
    if test.exists():
        t = run(["-m", "pytest", "-q", "-p", "no:cacheprovider", str(test)])
        if t.returncode != 0:
            errors.append("tester feiler: " + (t.stdout.strip().splitlines() or ["?"])[-1])
    else:
        errors.append("testfilen mangler")
    return {"ok": not errors, "errors": errors, "build_line": b.stdout.strip()[:300], "preset": target}


def discard(name: str) -> dict:
    """Slett filene til en mislykket modell (bare de tre standardfilene)."""
    if not NAME_RE.match(name or ""):
        raise ValueError("ugyldig navn")
    removed = []
    for rel in (f"models/{name}.py", f"presets/{name}.toml", f"tests/test_{name}.py"):
        f = ROOT / rel
        if f.exists():
            f.unlink()
            removed.append(rel)
    return {"ok": True, "removed": removed}


def public(job: dict) -> dict:
    return {k: v for k, v in job.items() if k != "proc"}


def get(job_id: str) -> dict:
    job = _jobs.get(job_id)
    if not job:
        raise KeyError(job_id)
    return public(job)


def cancel(job_id: str) -> dict:
    job = _jobs.get(job_id)
    if job and job.get("proc"):
        job["proc"].kill()
        job["log"].append("Avbrutt.")
    return {"ok": True}
