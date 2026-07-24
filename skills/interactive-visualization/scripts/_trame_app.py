#!/usr/bin/env python3
"""_trame_app.py - trame Web visualization for cavity simulation (skill app).

Launched as a subprocess by trame_backend.py (or run directly). Renders the
3D electric-field distribution of a solved cavity mode in the browser with
VTK server-side rendering and exposes interactive controls.

Stack:  VTK (C++, via PyVista)  ->  PyVista (Python scene)  ->  trame (Web app).

Correctness note: the E-field is reconstructed from the edge-element
eigenvectors (modes.json) using the Whitney basis at tet centroids:
    E(x_c) = sum_e  x_e * 0.25 (grad_lambda_j - grad_lambda_i)
The free-DOF / edge-tet topology comes from a fresh cavity.discretize assembly
of the run's mesh.msh + matrices.npz (NOT the naive reshape in data_loader).

Features (baked into the interactive-visualization skill):
  * Mode selector + field component (|E|, Ex, Ey, Ez) per mode
  * Slice plane (axis X/Y/Z + position slider) showing the interior |E|
  * E-direction vector arrows (glyphs) with scale control
  * Screenshot export (PNG) and orbiting video export (MP4 via imageio-ffmpeg)
  * JSON API via command-file polling (set_mode / set_slice / toggle_arrows /
    screenshot / export_video / set_field_component / set_camera / set_isosurface)
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import threading
import time
from pathlib import Path

import numpy as np
import numpy.linalg as la

# ---------------------------------------------------------------------------
# sys.path: scripts dir, project build/python (cavity.* modules), project root
# ---------------------------------------------------------------------------
_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

_PROJECT_ROOT = _SCRIPTS_DIR.parent.parent.parent
_BUILD_PY = _PROJECT_ROOT / "build" / "python"
if str(_BUILD_PY) not in sys.path:
    sys.path.insert(0, str(_BUILD_PY))

import pyvista as pv  # noqa: E402
from trame.app import get_server  # noqa: E402
from trame.ui.vuetify import VAppLayout  # noqa: E402
from trame.widgets import vuetify, html  # noqa: E402
from pyvista.trame.ui import get_viewer  # noqa: E402

import cavity.mesh_parse as cmp  # noqa: E402
import cavity.material as cmat  # noqa: E402
import cavity.discretize as cdisc  # noqa: E402

TET_EDGES = [(0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3)]
AXIS_NORMAL = {"x": [1, 0, 0], "y": [0, 1, 0], "z": [0, 0, 1]}
COMMAND_FILE = "_trame_commands.json"


# ---------------------------------------------------------------------------
# Field reconstruction (Whitney basis, edge elements)
# ---------------------------------------------------------------------------
def _gradients(p):
    J = np.column_stack([p[1] - p[0], p[2] - p[0], p[3] - p[0]]).T
    Jinv = la.inv(J)
    g = [Jinv[:, 0], Jinv[:, 1], Jinv[:, 2]]
    g0 = -(g[0] + g[1] + g[2])
    return [g0, g[0], g[1], g[2]]


def reconstruct_field(run_dir: Path, modes):
    """Return (nodes, tets, centroids, Edir_per_mode) for the run."""
    mp = cmp.MeshParser.parse(str(run_dir / "mesh.msh"))
    if not mp.ok:
        raise RuntimeError(f"mesh parse failed: {mp.error}")
    mh = mp.mesh
    lib = cmat.MaterialLibrary()
    cav = cmat.Material(); cav.epsilon_r = 1.0; cav.mu_r = 1.0; lib.cavity_default = cav
    wal = cmat.Material(); wal.is_pec = True; lib.wall_default = wal
    di = cdisc.DiscretizeInput()
    di.mesh = mh; di.materials = lib; di.pec_walls = True
    res = cdisc.Discretizer().assemble(di)

    free_dof = np.array(res.free_dof)
    edge_tets = mh.edge_tets
    nodes = np.array([[n.x, n.y, n.z] for n in mh.nodes])
    tets = np.array([[int(t[0]), int(t[1]), int(t[2]), int(t[3])] for t in mh.tets])
    n_tet = len(tets)

    n_modes = len(modes)
    xs = [np.array(m["field"], dtype=float) for m in modes]
    Efield = np.zeros((n_tet, 3, n_modes))
    centroids = np.zeros((n_tet, 3))
    for t in range(n_tet):
        T = tets[t]; p = nodes[T]
        centroids[t] = p.mean(axis=0)
        g = _gradients(p)
        for k, (a, b) in enumerate(TET_EDGES):
            ge = edge_tets[t * 6 + k]
            dof = free_dof[ge]
            if dof < 0:
                continue
            vec = 0.25 * (g[b] - g[a])
            for mi in range(n_modes):
                Efield[t, :, mi] += xs[mi][dof] * vec

    # Per-mode direction*magnitude (normalized so |E| in [0,1] for glyphs)
    mag = np.linalg.norm(Efield, axis=1)            # (n_tet, n_modes)
    mag_max = np.maximum(mag.max(axis=0), 1e-30)    # (n_modes,)
    Edir = Efield / mag_max[None, None, :]          # directional, [0,1] magnitude
    return nodes, tets, centroids, Efield, Edir, mag


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def parse_args(argv=None):
    p = argparse.ArgumentParser(description="trame Web cavity visualization")
    p.add_argument("--run-dir", required=True, help="simulation run directory")
    p.add_argument("--port", type=int, default=8080)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--mode-index", type=int, default=None)
    return p.parse_args(argv)


# ---------------------------------------------------------------------------
# Build PyVista tetrahedral grid with per-mode scalar arrays
# ---------------------------------------------------------------------------
def build_grid(nodes, tets, modes, Efield, Edir, mag):
    n_tet = len(tets)
    cells = np.empty((n_tet, 5), dtype=np.int64)
    cells[:, 0] = 4
    cells[:, 1:] = tets
    ct = np.full(n_tet, pv.CellType.TETRA, dtype=np.uint8)
    grid = pv.UnstructuredGrid(cells.ravel(), ct, nodes)
    for mi, m in enumerate(modes):
        lab = m["label"]
        grid.cell_data[f"|E|_{lab}"] = mag[:, mi]
        grid.cell_data[f"Ex_{lab}"] = Efield[:, 0, mi]
        grid.cell_data[f"Ey_{lab}"] = Efield[:, 1, mi]
        grid.cell_data[f"Ez_{lab}"] = Efield[:, 2, mi]
    return grid


def active_name(label, comp):
    return f"{comp}_{label}"


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main(argv=None):
    args = parse_args(argv)
    run_dir = Path(args.run_dir).resolve()

    # --- load modes.json ---
    with open(run_dir / "modes.json", "r", encoding="utf-8") as f:
        modes = json.load(f)["modes"]
    for i, m in enumerate(modes):
        m.setdefault("label", f"mode_{i}")

    # --- reconstruct field ---
    nodes, tets, centroids, Efield, Edir, mag = reconstruct_field(run_dir, modes)
    grid = build_grid(nodes, tets, modes, Efield, Edir, mag)

    mode_labels = [m["label"] for m in modes]
    mode_index0 = args.mode_index if args.mode_index is not None else 0
    mode_index0 = min(max(mode_index0, 0), len(modes) - 1)

    # glyph subsampling (target ~700 arrows)
    step = max(1, len(centroids) // 700)
    arrow_pts_idx = slice(0, None, step)

    # --- plotter ---
    plotter = pv.Plotter(off_screen=True)
    plotter.add_axes()
    plotter.set_background("white")
    plotter.add_mesh(
        grid,
        scalars=active_name(mode_labels[mode_index0], "|E|"),
        cmap="viridis", show_edges=False, opacity=0.85, name="main_mesh",
    )
    surf = grid.extract_surface(algorithm="dataset_surface")
    plotter.add_mesh(surf, style="wireframe", color="#888888", opacity=0.12, name="surface")
    plotter.camera_position = "iso"
    plotter.reset_camera()

    bounds = grid.bounds
    axis_ranges = {
        "x": (bounds[0], bounds[1]),
        "y": (bounds[2], bounds[3]),
        "z": (bounds[4], bounds[5]),
    }

    # --- trame server (vue2) ---
    server = get_server(client_type="vue2")
    state, ctrl = server.state, server.controller
    state.trame__title = "Cavity Field Visualization (PyVista + trame)"
    state.active_mode = mode_labels[mode_index0]
    state.field_component = "|E|"
    state.slice_axis = "z"
    state.slice_position = (bounds[4] + bounds[5]) / 2.0
    state.slice_visible = False
    state.arrows_visible = False
    state.arrows_scale = 0.6
    state.iso_visible = False
    state.iso_threshold = 0.6
    state.snack = False
    state.snack_text = ""
    state.mode_options = [{"text": l, "value": l} for l in mode_labels]
    state.comp_options = [
        {"text": "Magnitude |E|", "value": "|E|"},
        {"text": "Ex", "value": "Ex"},
        {"text": "Ey", "value": "Ey"},
        {"text": "Ez", "value": "Ez"},
    ]
    state.axis_options = [
        {"text": "X", "value": "x"},
        {"text": "Y", "value": "y"},
        {"text": "Z", "value": "z"},
    ]

    def _mi():
        return mode_labels.index(state.active_mode)

    def _add_slice(position):
        try:
            plotter.remove_actor("slice_plane")
        except Exception:
            pass
        axis = state.slice_axis
        normal = AXIS_NORMAL[axis]
        c = list(grid.center)
        c[{"x": 0, "y": 1, "z": 2}[axis]] = float(position)
        field = active_name(state.active_mode, state.field_component)
        try:
            sliced = grid.slice(normal=normal, origin=c)
            if sliced.n_cells > 0:
                plotter.add_mesh(
                    sliced,
                    scalars=field if field in sliced.cell_data else None,
                    cmap="plasma", name="slice_plane", show_edges=True,
                )
        except Exception:
            pass

    def _add_arrows():
        try:
            plotter.remove_actor("arrows")
        except Exception:
            pass
        if not state.arrows_visible:
            return
        mi = _mi()
        pts = pv.PolyData(centroids[arrow_pts_idx])
        e = Edir[arrow_pts_idx, :, mi]
        pts["E"] = e
        pts["|E|"] = np.linalg.norm(e, axis=1)
        try:
            glyph = pts.glyph(orient="E", scale="|E|", factor=state.arrows_scale,
                              geom=pv.Arrow())
            plotter.add_mesh(glyph, scalars="|E|", cmap="coolwarm",
                             name="arrows", opacity=0.9)
        except Exception:
            pass

    def _add_iso():
        try:
            plotter.remove_actor("isosurface")
        except Exception:
            pass
        if not state.iso_visible:
            return
        field = active_name(state.active_mode, state.field_component)
        if field not in grid.cell_data:
            return
        try:
            grid.set_active_scalars(field)
            mx = float(grid.cell_data[field].max()) or 1.0
            iso_v = float(state.iso_threshold) * mx
            contour = grid.contour(isosurfaces=[iso_v], scalars=field)
            if contour.n_cells > 0:
                plotter.add_mesh(contour, color="orange", opacity=0.6, name="isosurface")
        except Exception:
            pass

    @state.change("active_mode", "field_component")
    def on_field_change(active_mode, field_component, **kwargs):
        field = active_name(active_mode, field_component)
        plotter.clear()
        plotter.add_mesh(
            grid, scalars=field, cmap="viridis", show_edges=False,
            opacity=0.85, name="main_mesh",
        )
        plotter.add_mesh(surf, style="wireframe", color="#888888",
                         opacity=0.12, name="surface")
        if state.slice_visible:
            _add_slice(state.slice_position)
        if state.arrows_visible:
            _add_arrows()
        if state.iso_visible:
            _add_iso()
        ctrl.view_update()

    @state.change("slice_visible", "slice_axis", "slice_position")
    def on_slice(**kwargs):
        if state.slice_visible:
            _add_slice(state.slice_position)
        else:
            try:
                plotter.remove_actor("slice_plane")
            except Exception:
                pass
        ctrl.view_update()

    @state.change("arrows_visible", "arrows_scale")
    def on_arrows(**kwargs):
        _add_arrows()
        ctrl.view_update()

    @state.change("iso_visible", "iso_threshold")
    def on_iso(**kwargs):
        _add_iso()
        ctrl.view_update()

    # --- export: screenshot ---
    def do_screenshot():
        out = run_dir / "export"
        out.mkdir(exist_ok=True)
        ts = time.strftime("%Y%m%d_%H%M%S")
        path = out / f"screenshot_{state.active_mode}_{ts}.png"
        try:
            plotter.render()
            plotter.screenshot(str(path), window_size=(1280, 960))
            state.snack_text = f"截图已保存: {path}"
        except Exception as e:
            state.snack_text = f"截图失败: {e}"
        state.snack = True

    # --- export: orbiting video (MP4) ---
    def do_video():
        import subprocess
        import tempfile

        out = run_dir / "export"
        out.mkdir(exist_ok=True)
        ts = time.strftime("%Y%m%d_%H%M%S")
        path = out / f"orbit_{state.active_mode}_{ts}.mp4"
        n = 90
        fps = 25
        try:
            import imageio_ffmpeg
            ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        except Exception as e:
            state.snack_text = f"视频失败: 未找到 ffmpeg ({e})"
            state.snack = True
            return

        tmp = tempfile.mkdtemp(prefix="cavity_vid_")
        try:
            fp = np.array(plotter.camera.focal_point, dtype=float)
            pos = np.array(plotter.camera.position, dtype=float)
            r = float(np.linalg.norm(pos - fp))
            frame_paths = []
            for i in range(n):
                th = 2.0 * math.pi * i / n
                plotter.camera.position = (fp[0] + r * math.cos(th),
                                           fp[1] + r * math.sin(th), fp[2])
                plotter.render()
                fp_i = os.path.join(tmp, f"frame_{i:04d}.png")
                plotter.screenshot(fp_i, window_size=(1280, 960))
                frame_paths.append(fp_i)
            # Encode with bundled ffmpeg (avoids pyvista.open_movie/imageio clash)
            cmd = [
                ffmpeg_exe, "-y", "-framerate", str(fps),
                "-i", os.path.join(tmp, "frame_%04d.png"),
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "23",
                str(path),
            ]
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if path.exists() and path.stat().st_size > 0:
                state.snack_text = f"视频已保存: {path}"
            else:
                err = res.stderr.decode(errors="ignore")[-300:]
                state.snack_text = f"视频编码失败: {err}"
        except Exception as e:
            state.snack_text = f"视频失败: {e}"
        finally:
            try:
                for f in os.listdir(tmp):
                    os.remove(os.path.join(tmp, f))
                os.rmdir(tmp)
            except Exception:
                pass
        state.snack = True

    ctrl.add("export_screenshot", do_screenshot)
    ctrl.add("export_video", do_video)

    # --- command-file polling (JSON API) ---
    cmd_file = run_dir / COMMAND_FILE

    def apply_command(cmd):
        action = cmd.get("action")
        p = cmd.get("params", {}) or {}
        try:
            if action == "set_mode" and "mode" in p:
                state.active_mode = p["mode"]
            elif action == "set_field_component" and "component" in p:
                state.field_component = p["component"]
            elif action == "set_slice":
                if "axis" in p:
                    state.slice_axis = p["axis"]
                if "position" in p:
                    state.slice_position = float(p["position"])
                state.slice_visible = True
            elif action in ("toggle_arrows", "set_arrows"):
                state.arrows_visible = bool(p.get("visible", True))
            elif action == "screenshot":
                do_screenshot()
            elif action == "export_video":
                do_video()
            elif action == "set_camera" and "position" in p and "focal_point" in p:
                plotter.camera.position = list(p["position"])
                plotter.camera.focal_point = list(p["focal_point"])
                plotter.render()
                ctrl.view_update()
            elif action == "set_isosurface":
                if "value" in p:
                    state.iso_threshold = float(p["value"])
                state.iso_visible = True
        except Exception:
            pass

    def poll_loop():
        while True:
            time.sleep(0.4)
            if cmd_file.exists():
                try:
                    data = json.loads(cmd_file.read_text(encoding="utf-8"))
                    if isinstance(data, list):
                        for c in data:
                            apply_command(c)
                    cmd_file.unlink(missing_ok=True)
                except Exception:
                    pass

    threading.Thread(target=poll_loop, daemon=True).start()

    # --- UI ---
    with VAppLayout(server) as layout:
        with vuetify.VAppBar(dense=True, color="primary", app=True):
            vuetify.VToolbarTitle("Cavity |E| — PyVista + trame")
            vuetify.VSpacer()
            vuetify.VSelect(
                v_model=("active_mode",), items=("mode_options", state.mode_options),
                label="Mode", dense=True, hide_details=True, style="max-width: 170px",
            )
            vuetify.VSelect(
                v_model=("field_component",), items=("comp_options", state.comp_options),
                label="Component", dense=True, hide_details=True, style="max-width: 150px",
            )
            vuetify.VDivider(vertical=True, classes="mx-2")
            vuetify.VSelect(
                v_model=("slice_axis",), items=("axis_options", state.axis_options),
                label="Slice axis", dense=True, hide_details=True, style="max-width: 110px",
            )
            vuetify.VCheckbox(v_model=("slice_visible",), label="Slice",
                              dense=True, hide_details=True)
            a0, a1 = axis_ranges["z"]
            vuetify.VSlider(
                v_model=("slice_position",), min=a0, max=a1,
                step=max((a1 - a0) / 100.0, 1e-6), label="Pos",
                dense=True, hide_details=True, style="max-width: 170px",
                disabled=("!slice_visible",),
            )
            vuetify.VDivider(vertical=True, classes="mx-2")
            vuetify.VCheckbox(v_model=("arrows_visible",), label="Arrows",
                              dense=True, hide_details=True)
            vuetify.VSlider(
                v_model=("arrows_scale",), min=0.1, max=2.0, step=0.05,
                label="Scale", dense=True, hide_details=True, style="max-width: 150px",
                disabled=("!arrows_visible",),
            )
            vuetify.VDivider(vertical=True, classes="mx-2")
            vuetify.VBtn("截图", color="success", dense=True, click="export_screenshot")
            vuetify.VBtn("视频", color="warning", dense=True, click="export_video")
        with vuetify.VMain():
            with vuetify.VContainer(fluid=True, style="height: 100%"):
                viewer = get_viewer(plotter, server=server)
                ctrl.view_update = viewer.update
                viewer.ui(mode="trame", collapse_menu=False, add_menu=True)
        vuetify.VSnackbar(v_model=("snack", False), timeout=6000,
                          v_on="snack = false",
                          children=[html.Span("{{ snack_text }}")])

    print(f"[cavity_viz] serving on http://{args.host}:{args.port}", flush=True)
    server.start(port=args.port, host=args.host, open_browser=False)


if __name__ == "__main__":
    main()
