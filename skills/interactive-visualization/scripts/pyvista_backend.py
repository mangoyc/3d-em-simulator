"""pyvista_backend.py - PyVista/VTK offline analysis backend.

Provides high-quality visualization operations including isosurface extraction,
slice plane rendering, streamline integration, and volume rendering. All outputs
are PNG screenshots at 1920x1080+ resolution, written atomically to run_dir.

Requirements addressed:
- 4.1: PyVista backend uses pyvista library
- 4.2: Isosurface operation: extract isosurfaces from 3D scalar field
- 4.3: Slice operation: cut mesh at specified plane, render field color map
- 4.4: Streamline operation: integrate along vector field from seed points
- 4.5: Volume operation: volume rendering with transfer function (GPU)
- 4.6: Export PNG screenshot at 1920x1080+ resolution
- 4.7: Report "pyvista not installed" if pyvista unavailable
- 7.5: PNG file <= 20MB, resolution >= 1920x1080
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

# Support both package-relative and direct imports
try:
    from .data_loader import FieldData, MeshData, ModeInfo, SimulationData
    from .backend_router import Result
except ImportError:
    from data_loader import FieldData, MeshData, ModeInfo, SimulationData
    from backend_router import Result

# Add project root for write_atomic access
_PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from skills._common.io import write_atomic

# Guard pyvista import - may not be installed
try:
    import pyvista as pv

    PYVISTA_AVAILABLE = True
except ImportError:
    pv = None  # type: ignore[assignment]
    PYVISTA_AVAILABLE = False

# Default render resolution (width, height)
_DEFAULT_RESOLUTION = (1920, 1080)
# Maximum PNG file size in bytes (20 MB)
_MAX_PNG_SIZE = 20 * 1024 * 1024
# Install message for missing pyvista
_PYVISTA_INSTALL_MSG = "pyvista not installed, please install: pip install pyvista"


def _init_rendering() -> None:
    """Initialize PyVista rendering mode.

    Uses GPU rendering by default. Set env PYVISTA_OFF_SCREEN=1 for headless.
    """
    if not PYVISTA_AVAILABLE or pv is None:
        return
    if os.environ.get("PYVISTA_OFF_SCREEN", "").lower() in ("1", "true", "yes"):
        pv.OFF_SCREEN = True
    else:
        pv.OFF_SCREEN = False


def _use_offscreen() -> bool:
    """Return whether to use off-screen rendering."""
    return os.environ.get("PYVISTA_OFF_SCREEN", "").lower() in ("1", "true", "yes")


class PyVistaBackend:
    """PyVista/VTK analysis backend with GPU support.

    Provides isosurface, slice, streamline, and volume rendering operations.
    Uses GPU rendering when available, saves PNG screenshots.
    """

    def __init__(self, run_dir: str):
        self.run_dir = Path(run_dir)

    def render(self, command: dict, data: SimulationData) -> Result:
        """Execute a PyVista visualization operation.

        Args:
            command: Visualization command dict with 'operation' and 'params'.
            data: Loaded simulation data.

        Returns:
            Result with artifact paths or error information.
        """
        if not PYVISTA_AVAILABLE:
            return Result(ok=False, error=_PYVISTA_INSTALL_MSG)

        _init_rendering()

        operation = command.get("operation", "isosurface")
        params = command.get("params", {})

        if operation == "isosurface":
            return self._render_isosurface(command, data, params)
        elif operation == "slice":
            return self._render_slice(command, data, params)
        elif operation == "streamline":
            return self._render_streamline(command, data, params)
        elif operation == "volume":
            return self._render_volume(command, data, params)
        else:
            return Result(ok=False, error=f"unknown pyvista operation: {operation}")

    # ------------------------------------------------------------------
    # Grid construction
    # ------------------------------------------------------------------

    def _build_unstructured_grid(
        self, mesh: MeshData, field: Optional[FieldData] = None
    ) -> "pv.UnstructuredGrid":
        """Build a PyVista UnstructuredGrid from mesh and optional field data."""
        import vtk

        n_cells = mesh.n_elements

        # Build VTK cell array: for each tet, prepend the count (4)
        cells = np.empty((n_cells, 5), dtype=np.int64)
        cells[:, 0] = 4
        cells[:, 1:] = mesh.tetrahedra
        cells_flat = cells.ravel()

        # Cell types: VTK_TETRA = 10
        cell_types = np.full(n_cells, vtk.VTK_TETRA, dtype=np.uint8)

        # Create UnstructuredGrid
        grid = pv.UnstructuredGrid(cells_flat, cell_types, mesh.nodes.copy())

        # Attach field data as cell data if provided
        if field is not None:
            grid.cell_data["E_magnitude"] = field.magnitude.copy()
            grid.cell_data["E_field"] = field.vectors.copy()
            grid.cell_data["Ex"] = field.vectors[:, 0].copy()
            grid.cell_data["Ey"] = field.vectors[:, 1].copy()
            grid.cell_data["Ez"] = field.vectors[:, 2].copy()

        return grid

    # ------------------------------------------------------------------
    # Seed points for streamlines
    # ------------------------------------------------------------------

    def _create_seed_mesh(self, bounds: tuple) -> "pv.PolyData":
        """Create a seed mesh (point cloud) within the given bounds."""
        xmin, xmax, ymin, ymax, zmin, zmax = bounds
        n_per_dim = 4
        x = np.linspace(xmin, xmax, n_per_dim)
        y = np.linspace(ymin, ymax, n_per_dim)
        z = np.linspace(zmin, zmax, n_per_dim)
        xx, yy, zz = np.meshgrid(x, y, z, indexing="ij")
        points = np.column_stack([xx.ravel(), yy.ravel(), zz.ravel()])
        return pv.PolyData(points)

    # ------------------------------------------------------------------
    # PNG rendering and atomic save
    # ------------------------------------------------------------------

    def _render_and_save_png(
        self,
        plotter: "pv.Plotter",
        filename: str,
        resolution: Optional[Tuple[int, int]] = None,
    ) -> Result:
        """Render scene and save PNG atomically.

        Uses GPU rendering. Shows window briefly then saves screenshot.
        """
        if resolution is None:
            resolution = _DEFAULT_RESOLUTION

        width = max(resolution[0], 1920)
        height = max(resolution[1], 1080)

        target_path = str(self.run_dir / filename)
        dir_path = os.path.dirname(os.path.abspath(target_path))
        os.makedirs(dir_path, exist_ok=True)

        fd, tmp_path = tempfile.mkstemp(suffix=".png", dir=dir_path)
        os.close(fd)

        try:
            plotter.screenshot(
                tmp_path, window_size=(width, height), return_img=False
            )

            # Check file size <= 20 MB
            file_size = os.path.getsize(tmp_path)
            if file_size > _MAX_PNG_SIZE:
                os.unlink(tmp_path)
                return Result(
                    ok=False,
                    error=f"PNG file size ({file_size / 1024 / 1024:.1f} MB) exceeds 20 MB limit.",
                )

            # Atomic rename
            os.replace(tmp_path, target_path)
            return Result(ok=True, artifacts=[filename])

        except Exception as e:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            return Result(ok=False, error=f"PNG rendering failed: {e}")

    def _get_resolution(self, params: dict) -> Tuple[int, int]:
        """Extract resolution from params or use default."""
        res = params.get("resolution", list(_DEFAULT_RESOLUTION))
        if isinstance(res, (list, tuple)) and len(res) >= 2:
            return (max(int(res[0]), 1920), max(int(res[1]), 1080))
        return _DEFAULT_RESOLUTION

    # ------------------------------------------------------------------
    # Operations
    # ------------------------------------------------------------------

    def _render_isosurface(
        self, command: dict, data: SimulationData, params: Optional[dict] = None
    ) -> Result:
        """Extract and render isosurfaces from a scalar field."""
        if data.field is None:
            return Result(ok=False, error="no field data available for isosurface")

        if params is None:
            params = command.get("params", {})
        field_name = params.get("field", "E_magnitude")
        values = params.get("values", 5)
        resolution = self._get_resolution(params)

        grid = self._build_unstructured_grid(data.mesh, data.field)
        scalars = grid.cell_data.get(field_name)
        if scalars is None:
            return Result(ok=False, error=f"field '{field_name}' not available")

        # Compute evenly-spaced isovalues if integer given
        if isinstance(values, int):
            vmin, vmax = float(scalars.min()), float(scalars.max())
            if vmax - vmin < 1e-15:
                return Result(ok=False, error="field has zero range, cannot create isosurfaces")
            values = np.linspace(vmin, vmax, values + 2)[1:-1].tolist()

        grid_with_points = grid.cell_data_to_point_data()
        plotter = pv.Plotter(off_screen=_use_offscreen(), window_size=resolution)

        try:
            contours = grid_with_points.contour(isosurfaces=values, scalars=field_name)
            if contours.n_points == 0:
                plotter.close()
                return Result(ok=False, error="no geometry produced by isosurface extraction")
            plotter.add_mesh(contours, opacity=0.6, cmap="jet", scalars=field_name)
        except Exception as e:
            plotter.close()
            return Result(ok=False, error=f"isosurface extraction failed: {e}")

        plotter.add_axes()
        plotter.set_background("white")

        filename = f"isosurface_{field_name}.png"
        result = self._render_and_save_png(plotter, filename, resolution)
        plotter.close()
        return result

    def _render_slice(
        self, command: dict, data: SimulationData, params: Optional[dict] = None
    ) -> Result:
        """Cut mesh at a specified plane and render the field distribution."""
        if data.field is None:
            return Result(ok=False, error="no field data available for slice")

        if params is None:
            params = command.get("params", {})
        field_name = params.get("field", "E_magnitude")
        normal = params.get("normal", [0.0, 0.0, 1.0])
        resolution = self._get_resolution(params)

        grid = self._build_unstructured_grid(data.mesh, data.field)
        origin = params.get("origin")
        if origin is None:
            origin = list(grid.center)

        grid_with_points = grid.cell_data_to_point_data()
        plotter = pv.Plotter(off_screen=_use_offscreen(), window_size=resolution)

        try:
            sliced = grid_with_points.slice(normal=normal, origin=origin)
            if sliced.n_points == 0:
                plotter.close()
                return Result(ok=False, error="no geometry produced by slice operation")
            plotter.add_mesh(sliced, cmap="jet", scalars=field_name, show_scalar_bar=True)
        except Exception as e:
            plotter.close()
            return Result(ok=False, error=f"slice operation failed: {e}")

        plotter.add_mesh(grid.extract_surface(), style="wireframe", opacity=0.1, color="gray")
        plotter.add_axes()
        plotter.set_background("white")

        filename = "slice.png"
        result = self._render_and_save_png(plotter, filename, resolution)
        plotter.close()
        return result

    def _render_streamline(
        self, command: dict, data: SimulationData, params: Optional[dict] = None
    ) -> Result:
        """Generate streamlines along a vector field."""
        if data.field is None:
            return Result(ok=False, error="no field data available for streamlines")

        if params is None:
            params = command.get("params", {})
        resolution = self._get_resolution(params)

        grid = self._build_unstructured_grid(data.mesh, data.field)
        if "E_field" not in grid.cell_data:
            return Result(ok=False, error="vector field 'E_field' not available for streamlines")

        grid_with_points = grid.cell_data_to_point_data()
        bounds = grid.bounds
        seed_mesh = self._create_seed_mesh(bounds)

        # Compute max integration length from mesh size
        xmin, xmax, ymin, ymax, zmin, zmax = bounds
        max_dim = max(xmax - xmin, ymax - ymin, zmax - zmin)
        max_length = max_dim * 10.0
        tube_radius = max_dim * 0.01

        plotter = pv.Plotter(off_screen=_use_offscreen(), window_size=resolution)

        try:
            streamlines = grid_with_points.streamlines_from_source(
                seed_mesh,
                vectors="E_field",
                max_length=max_length,
                integration_direction="both",
            )
            if streamlines.n_points > 0:
                plotter.add_mesh(
                    streamlines.tube(radius=tube_radius),
                    scalars="E_magnitude" if "E_magnitude" in streamlines.point_data else None,
                    cmap="jet",
                )
            else:
                plotter.add_mesh(grid.extract_surface(), style="wireframe", opacity=0.3)
        except Exception as e:
            plotter.close()
            return Result(ok=False, error=f"streamline generation failed: {e}")

        plotter.add_mesh(grid.extract_surface(), style="wireframe", opacity=0.1, color="gray")
        plotter.add_axes()
        plotter.set_background("white")

        filename = "streamlines.png"
        result = self._render_and_save_png(plotter, filename, resolution)
        plotter.close()
        return result

    def _render_volume(
        self, command: dict, data: SimulationData, params: Optional[dict] = None
    ) -> Result:
        """Volume rendering of a 3D scalar field using GPU transfer function.

        For unstructured grids, resamples to a structured ImageData grid first,
        then applies GPU-accelerated volume rendering.
        """
        if data.field is None:
            return Result(ok=False, error="no field data available for volume rendering")

        if params is None:
            params = command.get("params", {})
        field_name = params.get("field", "E_magnitude")
        resolution = self._get_resolution(params)

        grid = self._build_unstructured_grid(data.mesh, data.field)
        scalars = grid.cell_data.get(field_name)
        if scalars is None:
            return Result(ok=False, error=f"field '{field_name}' not available for volume rendering")

        grid_with_points = grid.cell_data_to_point_data()

        # Volume rendering requires structured data (ImageData).
        # Resample unstructured grid onto a regular grid.
        try:
            bounds = grid.bounds
            xmin, xmax, ymin, ymax, zmin, zmax = bounds
            # Create a uniform grid covering the mesh bounds
            nx, ny, nz = 30, 30, 30  # resolution of the volume grid
            image_grid = pv.ImageData(
                dimensions=(nx, ny, nz),
                spacing=(
                    (xmax - xmin) / (nx - 1),
                    (ymax - ymin) / (ny - 1),
                    (zmax - zmin) / (nz - 1),
                ),
                origin=(xmin, ymin, zmin),
            )
            # Resample field onto the uniform grid
            resampled = image_grid.sample(grid_with_points)
        except Exception as e:
            return Result(ok=False, error=f"volume resampling failed: {e}")

        plotter = pv.Plotter(off_screen=_use_offscreen(), window_size=resolution)

        try:
            plotter.add_volume(
                resampled,
                scalars=field_name,
                opacity="linear",
                cmap="jet",
                shade=False,
            )
        except Exception as e:
            plotter.close()
            return Result(ok=False, error=f"volume rendering failed: {e}")

        plotter.add_axes()
        plotter.set_background("white")

        filename = "volume.png"
        result = self._render_and_save_png(plotter, filename, resolution)
        plotter.close()
        return result
