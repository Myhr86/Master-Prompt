"""Visualisation: interactive HTML viewer, automated renders, 2D diagrams."""
from __future__ import annotations

import base64
import json
import math
import subprocess
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import networkx as nx  # noqa: E402
import numpy as np  # noqa: E402

VIEWER_DIR = Path(__file__).resolve().parent.parent / "viewer"


# ------------------------------------------------------------------ helpers
def graph_colors(puzzle) -> dict[int, int]:
    G = nx.Graph()
    for f in puzzle.topo.faces:
        G.add_node(f.id)
        for n in puzzle.topo.neighbors(f.id):
            G.add_edge(f.id, n)
    return nx.greedy_color(G, strategy="largest_first")


def _quantise(V: np.ndarray, F: np.ndarray) -> dict:
    lo = V.min(0)
    hi = V.max(0)
    sc = np.maximum(hi - lo, 1e-9) / 65535.0
    q = np.round((V - lo) / sc).astype(np.uint16)
    u32 = len(V) > 65535
    idx = F.astype(np.uint32 if u32 else np.uint16)
    return dict(pos=base64.b64encode(q.tobytes()).decode(), idx=base64.b64encode(idx.tobytes()).decode(),
                lo=lo.tolist(), scale=sc.tolist(), u32=u32)


def _data_url(path: Path) -> str:
    return "data:text/javascript;base64," + base64.b64encode(path.read_bytes()).decode()


def piece_records(puzzle) -> list[dict]:
    colors = graph_colors(puzzle)
    topo = puzzle.topo
    final = puzzle.final_face.id
    recs = []
    for f in topo.by_order:
        p = puzzle.pieces[f.id]
        nbrs = sorted(topo.faces[n].number for n in topo.neighbors(f.id))
        before = sorted(topo.faces[n].number for n in topo.neighbors(f.id) if topo.faces[n].order < f.order)
        male = sum(1 for eid, _ in f.loop if puzzle.edges[eid].has_knob and puzzle.edges[eid].male_face == f.id)
        female = sum(1 for eid, _ in f.loop if puzzle.edges[eid].has_knob and puzzle.edges[eid].female_face == f.id)
        recs.append(dict(id=f.id, number=f.number, order=f.order, row=f.row, kind=f.kind, color=int(colors[f.id]),
                         axis=[float(x) for x in f.axis], center=[float(x) for x in f.center],
                         neighbors=nbrs, before=before, male=male, female=female,
                         volume=float(p.mesh.volume), tris=int(len(p.mesh.faces)), final=f.id == final))
    return recs


def write_viewer(puzzle, out_html: Path, stand_mesh=None, title=None) -> Path:
    recs = piece_records(puzzle)
    for r in recs:
        m = puzzle.pieces[r["id"]].mesh
        r["geo"] = _quantise(np.asarray(m.vertices), np.asarray(m.faces))
    cfg = puzzle.cfg
    allv = np.vstack([puzzle.pieces[f.id].mesh.vertices for f in puzzle.topo.faces])
    ext = np.abs(allv).max(0)
    data = dict(pieces=recs, meta=dict(shape=cfg.shape.type, height=cfg.shape.height, diameter=cfg.shape.diameter,
                                       clearance=cfg.tolerance.clearance,
                                       extent=dict(x=float(ext[0]), y=float(ext[1]), z=float(ext[2]))))
    if stand_mesh is not None:
        data["stand"] = _quantise(np.asarray(stand_mesh.vertices), np.asarray(stand_mesh.faces))
    html = (VIEWER_DIR / "template.html").read_text(encoding="utf-8")
    html = html.replace("__TITLE__", title or cfg.name)
    html = html.replace("__THREE_URL__", _data_url(VIEWER_DIR / "vendor" / "three.module.min.js"))
    html = html.replace("__ORBIT_URL__", _data_url(VIEWER_DIR / "vendor" / "OrbitControls.js"))
    html = html.replace("__DATA__", json.dumps(data, separators=(",", ":")))
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(html, encoding="utf-8")
    return out_html


DEFAULT_PRESETS = [
    dict(name="01_assembled", hash="labels=1", hideUi=True),
    dict(name="02_assembled_top", hash="labels=1&view=top", hideUi=True),
    dict(name="03_assembled_bottom", hash="labels=1&view=bottom&stand=0", hideUi=True),
    dict(name="04_exploded", hash="mode=exploded&explode=28&labels=1", hideUi=True),
    dict(name="05_cross_section", hash="cut=x&cutpos=0&labels=0&view=cutview", hideUi=True),
    dict(name="06_interior_numbers", hash="cut=y&cutpos=0.05&labels=0&view=inside&color=uniform", hideUi=True),
    dict(name="07_rows", hash="color=rows&labels=0&stand=0", hideUi=True),
    dict(name="08_sequence_half", hash="seq=24&color=sequence&labels=1&stand=0&view=bottom", hideUi=True),
    dict(name="09_sequence_final", hash="seq=47&color=sequence&labels=1&stand=0&view=bottom", hideUi=True),
    dict(name="10_ui", hash="labels=1"),
]


def render_presets(html: Path, out_dir: Path, presets=None, n_pieces: int | None = None) -> list[Path]:
    presets = presets or DEFAULT_PRESETS
    if n_pieces:
        presets = [dict(p, hash=p["hash"].replace("seq=24", f"seq={n_pieces // 2}")
                        .replace("seq=47", f"seq={n_pieces - 1}")) for p in presets]
    out_dir.mkdir(parents=True, exist_ok=True)
    js = VIEWER_DIR / "screenshot.js"
    r = subprocess.run(["node", str(js), str(html), str(out_dir), json.dumps(presets)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=1800)
    if r.returncode != 0:
        raise RuntimeError(f"render failed: {r.stderr[-2000:]}")
    return [out_dir / (p["name"] + ".png") for p in presets]


# ------------------------------------------------------------------ 2D diagrams
def _outline_sphere_coords(puzzle, face):
    """Outline of a piece (nominal edge curves) in (azimuth deg, z) map coords."""
    pts = []
    for eid, fwd in face.loop:
        P = puzzle.edges[eid].pts
        pts.append(P if fwd else P[::-1])
    P = np.vstack(pts)
    return P


def assembly_map(puzzle, out_path: Path):
    """Unrolled map of the ring rows (azimuth vs meridian arc length) plus polar views of both caps."""
    topo, surf = puzzle.topo, puzzle.surf
    colors = graph_colors(puzzle)
    pal = plt.get_cmap("tab20")
    fig = plt.figure(figsize=(17, 11))
    gs = fig.add_gridspec(2, 3, width_ratios=[1, 3.2, 1], height_ratios=[1, 0.08])
    ax = fig.add_subplot(gs[0, 1])
    axb = fig.add_subplot(gs[0, 0])
    axt = fig.add_subplot(gs[0, 2])
    Lref = surf.rmax
    for f in topo.faces:
        P = _outline_sphere_coords(puzzle, f)
        s, phi, _, _ = surf.closest(P)
        col = pal(colors[f.id] % 20)
        if f.kind == "ring":
            ph = np.unwrap(phi)
            mid = 0.5 * (f.phi_lo + f.phi_hi)
            ph += 2 * np.pi * np.round((mid - ph.mean()) / (2 * np.pi))
            for shift in (-2 * np.pi, 0, 2 * np.pi):
                x = (ph + shift) * Lref
                ax.fill(x, s, color=col, alpha=0.55, lw=0.6, ec="k")
                cx = (mid + shift) * Lref
                if -0.2 <= mid + shift <= 2 * np.pi + 0.2:
                    ax.text(cx, 0.5 * (f.s_lo + f.s_hi), str(f.number), ha="center", va="center",
                            fontsize=11, weight="bold")
        else:
            a = axb if f.row < 0 else axt
            r = s if f.row < 0 else surf.length - s
            x, y = r * np.cos(phi), r * np.sin(phi)
            if f.row < 0:
                x = -x  # bottom view from below: mirror
            a.fill(x, y, color=col, alpha=0.55, lw=0.6, ec="k")
            a.text(0, 0, str(f.number), ha="center", va="center", fontsize=12, weight="bold")
    # neighbouring rings drawn around the caps for context
    for a, rows_k, bottom in ((axb, 0, True), (axt, len(topo.columns) - 1, False)):
        for f in topo.faces:
            if f.kind != "ring" or f.row != rows_k:
                continue
            P = _outline_sphere_coords(puzzle, f)
            s, phi, _, _ = surf.closest(P)
            r = s if bottom else surf.length - s
            x, y = r * np.cos(phi), r * np.sin(phi)
            if bottom:
                x = -x
            a.fill(x, y, color=pal(colors[f.id] % 20), alpha=0.3, lw=0.5, ec="k")
            mid = 0.5 * (f.phi_lo + f.phi_hi)
            rm = 0.5 * (f.s_lo + f.s_hi) if bottom else surf.length - 0.5 * (f.s_lo + f.s_hi)
            a.text((-1 if bottom else 1) * rm * math.cos(mid), rm * math.sin(mid), str(f.number),
                   ha="center", va="center", fontsize=9)
        a.set_aspect("equal")
        a.axis("off")
    axb.set_title("Bottom cap (seen from below)")
    axt.set_title("Top cap (seen from above)")
    ax.set_xlim(-0.05 * Lref, (2 * np.pi + 0.05) * Lref)
    ax.set_ylabel("meridian arc length from bottom pole [mm]")
    ax.set_xlabel("azimuth x radius [mm]  (unrolled; the map wraps around at the edges)")
    ax.set_aspect("equal")
    ax.set_title("Assembly map — numbers are the assembly order "
                 f"(start: piece 1, final locking piece: {len(topo.faces)})")
    note = fig.add_subplot(gs[1, :])
    note.axis("off")
    note.text(0.01, 0.5, "Pieces are numbered in assembly order. Each number is recessed on the INSIDE of the piece; "
              "the small arrow above it points toward the top pole. Ring rows are inserted row by row, "
              "each piece pushed straight in along its own surface normal.", fontsize=10, va="center")
    fig.tight_layout()
    fig.savefig(out_path, dpi=110)
    fig.savefig(out_path.with_suffix(".svg"))
    plt.close(fig)


def connector_detail(puzzle, out_path: Path, eid: int | None = None):
    """Cross-section style detail: both mating outlines (after clearance) around one knob,
    at the outer surface and at the inner surface, in the edge's chart."""
    from .surface import Chart

    topo = puzzle.topo
    if eid is None:
        cands = [e for e in puzzle.edges.values() if e.has_knob and topo.edges[e.edge_id].kind == "mer"]
        eid = cands[len(cands) // 2].edge_id
    ec = puzzle.edges[eid]
    P_tip = ec.pts[ec.tip_index]
    _, _, _, n = puzzle.surf.closest(P_tip[None])
    ch = Chart(puzzle.surf, P_tip, n[0], ec.pts[-1] - ec.pts[0])
    fig, axs = plt.subplots(1, 2, figsize=(13, 6.5))
    for ax, which, title in ((axs[0], "P", "outer surface (wall top)"), (axs[1], "i0", "inner surface (wall bottom)")):
        for fid, col in ((ec.left, "tab:blue"), (ec.right, "tab:orange")):
            pm = puzzle.base[fid]
            L = pm.loops[0]
            uv = ch.project(getattr(L, which))
            d = np.linalg.norm(uv, axis=1)
            msk = d < 14
            uvp = np.where(msk[:, None], uv, np.nan)
            ax.plot(uvp[:, 0], uvp[:, 1], color=col, lw=1.4,
                    label=f"piece #{topo.faces[fid].number}" + (" (inserted later)" if fid == ec.mover else ""))
        nom = ch.project(ec.pts)
        msk = np.linalg.norm(nom, axis=1) < 14
        ax.plot(np.where(msk, nom[:, 0], np.nan), np.where(msk, nom[:, 1], np.nan), "k--", lw=0.6,
                label="nominal shared curve")
        ax.set_aspect("equal")
        ax.set_xlim(-12, 12)
        ax.set_ylim(-12, 12)
        ax.grid(alpha=0.3)
        ax.set_title(f"Edge {eid}, {title}")
        ax.legend(loc="lower left", fontsize=8)
    c = puzzle.cfg
    fig.suptitle(f"Connector detail — total clearance {c.tolerance.clearance} mm (each wall offset "
                 f"{c.tolerance.clearance / 2:.3f} mm), neck {ec.params.get('wn', 0):.2f} mm, head "
                 f"Ø{2 * ec.params.get('rh', 0):.2f} mm")
    fig.tight_layout()
    fig.savefig(out_path, dpi=110)
    plt.close(fig)
    return eid


def wall_profile_detail(puzzle, out_path: Path):
    """Cross-sections through a knob wall showing the ruled wall direction vs. surface normal."""
    topo = puzzle.topo
    ec = next(e for e in puzzle.edges.values() if e.has_knob and topo.edges[e.edge_id].kind == "mer")
    fig, ax = plt.subplots(figsize=(8, 6))
    surf = puzzle.surf
    W = ec.rulings(surf, topo.faces[ec.mover].axis)
    _, _, _, n = surf.closest(ec.pts)
    ang = np.degrees(np.arccos(np.clip(np.einsum("ij,ij->i", W, n), -1, 1)))
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(ec.pts, axis=0), axis=1))])
    ax.plot(s, ang, label="wall tilt from surface normal [deg]")
    ax.plot(s, ec.b * ang.max(), "--", label="ruling blend b (scaled)")
    ax.set_xlabel("arc length along edge [mm]")
    ax.set_ylabel("deg")
    ax.legend()
    ax.set_title(f"Edge {ec.edge_id}: wall rulings follow the insertion axis of piece "
                 f"#{topo.faces[ec.mover].number} in the knob zone")
    fig.tight_layout()
    fig.savefig(out_path, dpi=100)
    plt.close(fig)
