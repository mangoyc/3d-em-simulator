---
name: "interactive-visualization"
description: "Interactive 3D electromagnetic field visualization with multi-backend support (Plotly/PyVista/trame)"
version: "0.1.0"
allowed-tools:
  - Read
  - Write
  - Bash
metadata:
  author: "cavity-team"
  license: "BSD-3-Clause"
---

# Interactive Visualization Skill

Interactive 3D electromagnetic field visualization with multi-backend support. This skill provides three visualization tiers:

1. **Plotly HTML** — lightweight zero-dependency browser preview
2. **PyVista offline** — high-quality offline analysis with PNG export and VTU output
3. **trame Web interactive** — full interactive Web visualization with ParaView-level browser interaction

## Capabilities

- **Plotly preview**: Generates self-contained HTML with 3D interactive scenes (mesh surface + E-field cone plot), multi-mode dropdown, and mode info panel.
- **Isosurface extraction**: Extracts and renders iso-surfaces from 3D scalar field data.
- **Slice plane**: Cuts the mesh at a user-selected plane (X/Y/Z axis + position slider) and renders the interior field distribution color map. Available in both PyVista and trame backends.
- **Vector field arrows**: Renders E-direction vector arrows (VTK glyphs) on a subsampled point cloud, oriented by the field vector and scaled by |E|, with a scale slider. trame backend only.
- **Streamline visualization**: Integrates along vector field to generate colored streamlines.
- **Volume rendering**: Direct volume rendering of 3D scalar fields with transfer functions.
- **VTU export**: Exports mesh and field data to ParaView-compatible .vtu format (pure Python, no VTK dependency).
- **trame Web service**: Launches an interactive Web visualization server with full browser-based 3D interaction (mode/component selectors, slice plane, vector arrows, **screenshot (PNG) and orbiting video (MP4) export**).

> **Field reconstruction note (important):** the E-field is reconstructed from the
> edge-element eigenvectors (`modes.json`) using the **Whitney basis** at tet
> centroids, with the free-DOF / edge-tet topology taken from a fresh
> `cavity.discretize` assembly of `mesh.msh` + `matrices.npz`. This is the
> correct reconstruction for Nédélec/Whitney edge elements — do **not** use the
> naive `(n_cells, 3)` reshape in `data_loader.interpolate_field`, which is wrong
> for edge DOFs. The trame backend (`_trame_app.py`) implements the Whitney path.

## Input Parameters

The skill accepts a JSON input file (Visualization_Command) with the following fields:

| Parameter   | Type    | Required | Default   | Description                                      |
|-------------|---------|----------|-----------|--------------------------------------------------|
| `run_dir`   | string  | yes      | —         | Path to simulation run directory                 |
| `backend`   | string  | no       | "plotly"  | Backend: "plotly", "pyvista", or "trame"         |
| `operation` | string  | no       | "preview" | Operation type (see below)                       |
| `mode`      | string/int | no    | —         | Mode selector: label (e.g. "TE101") or index     |
| `params`    | object  | no       | {}        | Operation-specific parameters                    |

### Supported Operations

| Operation      | Backend  | Description                              |
|----------------|----------|------------------------------------------|
| `preview`      | plotly   | Generate interactive HTML preview        |
| `isosurface`   | pyvista  | Extract and render isosurfaces           |
| `slice`        | pyvista  | Slice mesh at specified plane            |
| `streamline`   | pyvista  | Generate field streamlines               |
| `volume`       | pyvista  | Volume rendering of scalar field         |
| `export_vtu`   | pyvista  | Export to VTU format                     |
| `start_server` | trame    | Start interactive Web visualization      |

### Example Input

```json
{
  "run_dir": "work/box_te101",
  "backend": "plotly",
  "operation": "preview",
  "mode": "TE101"
}
```

### Natural Language Examples

- "显示 TE101 模式的电场分布"
- "绘制场强 0.5 的等值面"
- "在 z=0.02 平面切片显示场分布"
- "显示电场方向的矢量箭头"
- "显示电场流线"
- "TE101 模式体绘制"
- "导出全部模式为 VTU 格式"
- "启动 Web 交互可视化服务"
- "导出当前视角的截图 / 旋转视频"

## Output Artifacts

| File                 | Format | Description                                 |
|----------------------|--------|---------------------------------------------|
| `visualization.html` | HTML   | Plotly interactive 3D preview               |
| `*.png`             | PNG    | PyVista rendered screenshots (≥1920×1080)   |
| `field_*.vtu`       | VTU    | ParaView-compatible unstructured grid       |
| `export/screenshot_<mode>_*.png` | PNG | trame screenshot export (current view) |
| `export/orbit_<mode>_*.mp4` | MP4 | trame orbiting video export (needs imageio-ffmpeg) |
| `viz_status.json`   | JSON   | Execution status and artifact listing       |

### Status JSON Structure

```json
{
  "result": "success",
  "artifacts": ["visualization.html"],
  "elapsed_s": 2.3
}
```

## How to Run

```bash
python scripts/run_visualize.py <input.json> <run_dir>
```

Where:
- `<input.json>` — path to the Visualization_Command JSON file
- `<run_dir>` — simulation run directory containing mesh.msh, modes.json, post_summary.json

## Dependencies

### Required (Plotly backend)
- `plotly` — interactive HTML chart generation
- `numpy` — numerical computation
- `scipy` — scientific utilities

### Optional (PyVista backend)
- `pyvista` — 3D visualization and mesh processing
- `vtk` — automatically installed with pyvista

### Optional (trame backend)
- `trame` (>=3.0) — Web application framework
- `trame-vtk` — VTK rendering components for trame
- `trame-vuetify` — UI control components (vuetify **2**; `trame-vuetify3` is NOT used)
- `imageio-ffmpeg` — bundled ffmpeg binary, required for MP4 video export
- **Project `cavity.*` compiled modules** on `PYTHONPATH` (i.e. `build/python`): the
  trame backend re-runs `cavity.discretize` to obtain the edge-element topology for
  the correct Whitney-basis field reconstruction. The `_trame_app.py` adds
  `build/python` to `sys.path` automatically, so it just needs to be built.

### trame Web interactive — UI controls
Launch via the skill (`backend=trame`, `operation=start_server`) or directly:
```bash
PYTHONPATH=<project>/build/python \
python skills/interactive-visualization/scripts/_trame_app.py \
    --run-dir <run_dir> --port 8088 --host 127.0.0.1
```
The Web UI (top toolbar) exposes:
- **Mode** dropdown — select solved mode (TM010, TE011, …)
- **Component** dropdown — |E| / Ex / Ey / Ez
- **Slice axis** (X/Y/Z) + **Slice** checkbox + **Pos** slider — cut plane, interior colored by active component
- **Arrows** checkbox + **Scale** slider — E-direction vector glyphs
- **截图** (screenshot → PNG) and **视频** (orbiting MP4) export buttons — saved under `<run_dir>/export/`
- A snackbar reports the saved file path

Programmatic control is also available through the JSON API (see `_trame_api.py`):
`set_mode`, `set_slice`, `set_isosurface`, `set_camera`, `set_field_component`,
`screenshot`, `toggle_arrows`/`set_arrows`, `export_video` — dispatched by writing
commands to `<run_dir>/_trame_commands.json`, which the app polls.

## Integration with the `CavityDesign` facade

The high-level `cavity.CavityDesign` API (the PyAEDT-style facade in
`core/python/cavity/facade.py`) exposes a one-line `visualize()` entry point that
prepares all required run-dir artifacts and invokes this skill as a subprocess.
The facade is GPL-isolated: it never `import`s this skill, it only calls
`run_visualize.py` via a subprocess.

```python
from cavity import CavityDesign

design = CavityDesign("rect_te101")
design.modeler.add_box(0.03, 0.02, 0.04)
design.materials.assign_vacuum_cavity()
design.mesh(nx=12, ny=8, nz=16, use_gmsh=False)
design.setup(n_modes=6)
design.analyze()
design.post_process()

# 一键生成交互式 HTML 查看器（写到工作目录 visualization.html）
html = design.visualize(mode="TE101", backend="plotly", operation="preview")
print("Open:", html)
```

`CavityDesign.visualize()` performs the following before invoking `run_visualize.py`:

1. writes `modes.json` (frequencies + eigenvectors + mode labels) from the solved modes;
2. ensures `mesh.msh` exists — copying the Gmsh mesh, or dumping the in-memory box mesh
   to Gmsh MSH 2.2;
3. writes `visualization_command.json` and calls
   `run_visualize.py <command.json> <run_dir>`;
4. returns the path to `visualization.html`.

It raises `CavityDesignError` embedding this skill's `viz_status.json` error if the run
fails. `mode` may be a label (e.g. `"TE101"`) or an integer index; `backend` and
`operation` map directly to the fields documented above.
