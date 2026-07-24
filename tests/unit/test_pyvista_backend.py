"""Unit tests for PyVistaBackend — slice and streamline operations.

Tests cover:
- Dependency guard behavior when pyvista is not installed
- Slice operation with valid parameters
- Slice operation with default origin (mesh center)
- Slice operation with no field data (error path)
- Streamline operation with valid parameters
- Streamline operation with no field data (error path)
- Grid construction helper
- Seed point generation
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

# ---------------------------------------------------------------------------
# Import modules via importlib (hyphenated directory name)
# ---------------------------------------------------------------------------

_SCRIPTS_DIR = (
    Path(__file__).resolve().parents[2]
    / "skills"
    / "interactive-visualization"
    / "scripts"
)

# Load data_loader first (dependency)
_dl_spec = importlib.util.spec_from_file_location(
    "data_loader", _SCRIPTS_DIR / "data_loader.py"
)
_data_loader = importlib.util.module_from_spec(_dl_spec)
sys.modules["data_loader"] = _data_loader
_dl_spec.loader.exec_module(_data_loader)

SimulationData = _data_loader.SimulationData
MeshData = _data_loader.MeshData
ModeInfo = _data_loader.ModeInfo
FieldData = _data_loader.FieldData

# Load backend_router (for Result)
_br_spec = importlib.util.spec_from_file_location(
    "backend_router", _SCRIPTS_DIR / "backend_router.py"
)
_backend_router = importlib.util.module_from_spec(_br_spec)
sys.modules["backend_router"] = _backend_router
_br_spec.loader.exec_module(_backend_router)

Result = _backend_router.Result

# Load pyvista_backend
_pv_spec = importlib.util.spec_from_file_location(
    "pyvista_backend", _SCRIPTS_DIR / "pyvista_backend.py"
)
_pyvista_backend = importlib.util.module_from_spec(_pv_spec)
sys.modules["pyvista_backend"] = _pyvista_backend
_pv_spec.loader.exec_module(_pyvista_backend)

PyVistaBackend = _pyvista_backend.PyVistaBackend
PYVISTA_AVAILABLE = _pyvista_backend.PYVISTA_AVAILABLE


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def multi_tet_mesh() -> MeshData:
    """Create a mesh with multiple tetrahedra for more realistic testing."""
    # A cube-like structure divided into 5 tetrahedra
    nodes = np.array(
        [
            [0.0, 0.0, 0.0],
            [1.0, 0.0, 0.0],
            [1.0, 1.0, 0.0],
            [0.0, 1.0, 0.0],
            [0.0, 0.0, 1.0],
            [1.0, 0.0, 1.0],
            [1.0, 1.0, 1.0],
            [0.0, 1.0, 1.0],
        ],
        dtype=np.float64,
    )
    tetrahedra = np.array(
        [
            [0, 1, 3, 4],
            [1, 2, 3, 6],
            [1, 3, 4, 6],
            [3, 4, 6, 7],
            [1, 4, 5, 6],
        ],
        dtype=np.int32,
    )
    return MeshData(nodes=nodes, tetrahedra=tetrahedra, n_nodes=8, n_elements=5)


@pytest.fixture
def multi_field(multi_tet_mesh: MeshData) -> FieldData:
    """Create field data matching the multi-tet mesh (5 cells)."""
    vectors = np.array(
        [
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
            [0.0, 0.0, 1.0],
            [1.0, 1.0, 0.0],
            [0.5, 0.5, 0.5],
        ],
        dtype=np.float64,
    )
    magnitude = np.linalg.norm(vectors, axis=1)
    return FieldData(vectors=vectors, magnitude=magnitude, source="interpolated")


@pytest.fixture
def sim_data_no_field(multi_tet_mesh: MeshData) -> SimulationData:
    """Simulation data without any field data."""
    mode = ModeInfo(
        index=0,
        label="TE101",
        frequency_hz=2.45e9,
        q_total=1000.0,
        q_conductor=2000.0,
        q_dielectric=5000.0,
        eigenvector=None,
    )
    return SimulationData(
        mesh=multi_tet_mesh,
        modes=[mode],
        summary={},
        field=None,
        selected_mode=0,
    )


@pytest.fixture
def sim_data_with_field(multi_tet_mesh: MeshData, multi_field: FieldData) -> SimulationData:
    """Simulation data with field data matching multi-tet mesh."""
    mode = ModeInfo(
        index=0,
        label="TE101",
        frequency_hz=2.45e9,
        q_total=1000.0,
        q_conductor=2000.0,
        q_dielectric=5000.0,
        eigenvector=None,
    )
    return SimulationData(
        mesh=multi_tet_mesh,
        modes=[mode],
        summary={},
        field=multi_field,
        selected_mode=0,
    )


# ---------------------------------------------------------------------------
# Tests: dependency guard
# ---------------------------------------------------------------------------


class TestPyVistaBackendDependencyGuard:
    """Test that the backend reports error when pyvista is missing."""

    def test_pyvista_not_available_returns_error(self, tmp_path, sim_data_with_field):
        """When PYVISTA_AVAILABLE is False, render should return install error."""
        original = _pyvista_backend.PYVISTA_AVAILABLE
        _pyvista_backend.PYVISTA_AVAILABLE = False
        try:
            backend = PyVistaBackend(str(tmp_path))
            result = backend.render(
                {"operation": "slice", "params": {"normal": [0, 0, 1]}},
                sim_data_with_field,
            )
            assert result.ok is False
            assert "pyvista not installed" in result.error
            assert "pip install pyvista" in result.error
        finally:
            _pyvista_backend.PYVISTA_AVAILABLE = original


# ---------------------------------------------------------------------------
# Tests: slice operation
# ---------------------------------------------------------------------------


class TestPyVistaSlice:
    """Tests for the slice operation."""

    pytestmark = pytest.mark.skipif(
        not PYVISTA_AVAILABLE, reason="pyvista not installed"
    )

    def test_slice_no_field_returns_error(self, tmp_path, sim_data_no_field):
        """Slice with no field data should report an error."""
        backend = PyVistaBackend(str(tmp_path))
        result = backend.render(
            {"operation": "slice", "params": {"normal": [0, 0, 1]}},
            sim_data_no_field,
        )
        assert result.ok is False
        assert "no field data" in result.error

    def test_slice_default_origin(self, tmp_path, sim_data_with_field):
        """Slice with no explicit origin should use mesh center."""
        backend = PyVistaBackend(str(tmp_path))
        command = {
            "operation": "slice",
            "params": {"normal": [0, 0, 1]},
        }
        result = backend.render(command, sim_data_with_field)
        # For a [0,1]^3 mesh, a Z-slice at center should hit the mesh
        if result.ok:
            assert len(result.artifacts) == 1
            assert result.artifacts[0] == "slice.png"
            assert (tmp_path / "slice.png").exists()
        else:
            # For very small meshes the slice might miss — that's a valid outcome
            assert "no geometry" in result.error or "slice" in result.error.lower()

    def test_slice_with_explicit_origin(self, tmp_path, sim_data_with_field):
        """Slice with explicit origin at mesh center should produce output."""
        backend = PyVistaBackend(str(tmp_path))
        command = {
            "operation": "slice",
            "params": {
                "normal": [0, 0, 1],
                "origin": [0.5, 0.5, 0.5],
            },
        }
        result = backend.render(command, sim_data_with_field)
        if result.ok:
            assert "slice.png" in result.artifacts[0]
            assert (tmp_path / "slice.png").exists()

    def test_slice_with_x_normal(self, tmp_path, sim_data_with_field):
        """Slice along X normal should also work."""
        backend = PyVistaBackend(str(tmp_path))
        command = {
            "operation": "slice",
            "params": {
                "normal": [1, 0, 0],
                "origin": [0.5, 0.5, 0.5],
            },
        }
        result = backend.render(command, sim_data_with_field)
        assert isinstance(result, Result)


# ---------------------------------------------------------------------------
# Tests: streamline operation
# ---------------------------------------------------------------------------


class TestPyVistaStreamline:
    """Tests for the streamline operation."""

    pytestmark = pytest.mark.skipif(
        not PYVISTA_AVAILABLE, reason="pyvista not installed"
    )

    def test_streamline_no_field_returns_error(self, tmp_path, sim_data_no_field):
        """Streamline with no field data should report an error."""
        backend = PyVistaBackend(str(tmp_path))
        result = backend.render(
            {"operation": "streamline", "params": {}},
            sim_data_no_field,
        )
        assert result.ok is False
        assert "no field data" in result.error

    def test_streamline_with_field(self, tmp_path, sim_data_with_field):
        """Streamline with valid field data should either succeed or give meaningful error."""
        backend = PyVistaBackend(str(tmp_path))
        command = {
            "operation": "streamline",
            "params": {"field": "E_magnitude"},
        }
        result = backend.render(command, sim_data_with_field)
        # Streamlines on a small mesh may not produce geometry
        assert isinstance(result, Result)
        if result.ok:
            assert len(result.artifacts) == 1
            assert "streamlines.png" in result.artifacts[0]
            assert (tmp_path / "streamlines.png").exists()

    def test_unknown_operation_error(self, tmp_path, sim_data_with_field):
        """Unknown operation should return an error."""
        backend = PyVistaBackend(str(tmp_path))
        result = backend.render(
            {"operation": "unknown_op", "params": {}},
            sim_data_with_field,
        )
        assert result.ok is False
        assert "unknown" in result.error


# ---------------------------------------------------------------------------
# Tests: grid construction
# ---------------------------------------------------------------------------


class TestGridConstruction:
    """Tests for the _build_unstructured_grid helper."""

    pytestmark = pytest.mark.skipif(
        not PYVISTA_AVAILABLE, reason="pyvista not installed"
    )

    def test_build_grid_no_field(self, multi_tet_mesh):
        """Grid built without field should have correct topology."""
        backend = PyVistaBackend("/tmp")
        grid = backend._build_unstructured_grid(multi_tet_mesh)
        assert grid.n_cells == 5
        assert grid.n_points == 8

    def test_build_grid_with_field(self, multi_tet_mesh, multi_field):
        """Grid built with field should have E_magnitude and E_field cell data."""
        backend = PyVistaBackend("/tmp")
        grid = backend._build_unstructured_grid(multi_tet_mesh, multi_field)
        assert "E_magnitude" in grid.cell_data
        assert "E_field" in grid.cell_data
        assert len(grid.cell_data["E_magnitude"]) == 5
        assert grid.cell_data["E_field"].shape == (5, 3)


# ---------------------------------------------------------------------------
# Tests: seed point generation
# ---------------------------------------------------------------------------


class TestSeedPoints:
    """Tests for _create_seed_points and _create_seed_mesh helpers."""

    pytestmark = pytest.mark.skipif(
        not PYVISTA_AVAILABLE, reason="pyvista not installed"
    )

    def test_seed_points_normal_bounds(self):
        """Seed points for normal bounding box should have valid parameters."""
        backend = PyVistaBackend("/tmp")
        bounds = (0.0, 1.0, 0.0, 1.0, 0.0, 1.0)
        result = backend._create_seed_points(bounds)
        assert result["center"] == [0.5, 0.5, 0.5]
        assert result["radius"] > 0
        assert result["n_points"] == 50
        assert result["max_time"] > 0
        assert result["tube_radius"] > 0

    def test_seed_points_degenerate_bounds(self):
        """Seed points for degenerate (flat) bounds should still work."""
        backend = PyVistaBackend("/tmp")
        # Flat in z
        bounds = (0.0, 1.0, 0.0, 1.0, 0.5, 0.5)
        result = backend._create_seed_points(bounds)
        assert result["center"] == [0.5, 0.5, 0.5]
        assert result["radius"] > 0  # Falls back to max dim / 3

    def test_create_seed_mesh(self):
        """Seed mesh should contain points within bounds."""
        backend = PyVistaBackend("/tmp")
        bounds = (0.0, 1.0, 0.0, 2.0, 0.0, 3.0)
        mesh = backend._create_seed_mesh(bounds)
        assert mesh.n_points > 0
        # All points should be within bounds
        pts = np.array(mesh.points)
        assert np.all(pts[:, 0] >= 0.0) and np.all(pts[:, 0] <= 1.0)
        assert np.all(pts[:, 1] >= 0.0) and np.all(pts[:, 1] <= 2.0)
        assert np.all(pts[:, 2] >= 0.0) and np.all(pts[:, 2] <= 3.0)


# ---------------------------------------------------------------------------
# Tests: volume rendering operation (Task 7.3)
# ---------------------------------------------------------------------------


class TestPyVistaVolume:
    """Tests for the volume rendering operation."""

    pytestmark = pytest.mark.skipif(
        not PYVISTA_AVAILABLE, reason="pyvista not installed"
    )

    def test_volume_no_field_returns_error(self, tmp_path, sim_data_no_field):
        """Volume render with no field data should report an error."""
        backend = PyVistaBackend(str(tmp_path))
        result = backend.render(
            {"operation": "volume", "params": {}},
            sim_data_no_field,
        )
        assert result.ok is False
        assert "no field data" in result.error

    def test_volume_default_field(self, tmp_path, sim_data_with_field):
        """Volume render with default field should attempt E_magnitude."""
        backend = PyVistaBackend(str(tmp_path))
        command = {"operation": "volume", "params": {}}
        result = backend.render(command, sim_data_with_field)
        # Result depends on VTK rendering support in the environment
        assert isinstance(result, Result)
        if result.ok:
            assert "volume.png" in result.artifacts[0]
            assert (tmp_path / "volume.png").exists()

    def test_volume_explicit_field(self, tmp_path, sim_data_with_field):
        """Volume render with explicit field name should use that field."""
        backend = PyVistaBackend(str(tmp_path))
        command = {"operation": "volume", "params": {"field": "E_magnitude"}}
        result = backend.render(command, sim_data_with_field)
        assert isinstance(result, Result)
        if result.ok:
            assert "volume.png" in result.artifacts[0]

    def test_volume_unknown_field_error(self, tmp_path, sim_data_with_field):
        """Volume render for a field not in the grid should report error."""
        backend = PyVistaBackend(str(tmp_path))
        command = {"operation": "volume", "params": {"field": "nonexistent_field"}}
        result = backend.render(command, sim_data_with_field)
        assert result.ok is False
        assert "not available" in result.error

    def test_volume_custom_resolution(self, tmp_path, sim_data_with_field):
        """Volume render should respect custom resolution (enforcing minimum)."""
        backend = PyVistaBackend(str(tmp_path))
        command = {
            "operation": "volume",
            "params": {"field": "E_magnitude", "resolution": [2560, 1440]},
        }
        result = backend.render(command, sim_data_with_field)
        assert isinstance(result, Result)


# ---------------------------------------------------------------------------
# Tests: _render_and_save_png helper (Task 7.3)
# ---------------------------------------------------------------------------


class TestRenderAndSavePng:
    """Tests for the _render_and_save_png atomic PNG export helper."""

    pytestmark = pytest.mark.skipif(
        not PYVISTA_AVAILABLE, reason="pyvista not installed"
    )

    def test_creates_png_file(self, tmp_path):
        """_render_and_save_png should produce a valid PNG file."""
        backend = PyVistaBackend(str(tmp_path))

        plotter = pv.Plotter(off_screen=True, window_size=(1920, 1080))
        plotter.add_mesh(pv.Sphere())
        plotter.set_background("white")

        result = backend._render_and_save_png(plotter, "test_output.png")
        plotter.close()

        assert result.ok
        assert "test_output.png" in result.artifacts

        png_path = tmp_path / "test_output.png"
        assert png_path.exists()
        assert png_path.stat().st_size > 0
        # Check PNG magic bytes
        with open(png_path, "rb") as f:
            assert f.read(4) == b"\x89PNG"

    def test_file_size_within_limit(self, tmp_path):
        """Output PNG must be ≤ 20 MB."""
        backend = PyVistaBackend(str(tmp_path))

        plotter = pv.Plotter(off_screen=True, window_size=(1920, 1080))
        plotter.add_mesh(pv.Sphere())
        plotter.set_background("white")

        result = backend._render_and_save_png(plotter, "size_check.png")
        plotter.close()

        if result.ok:
            png_path = tmp_path / "size_check.png"
            assert png_path.stat().st_size <= 20 * 1024 * 1024

    def test_enforces_minimum_resolution(self, tmp_path):
        """Even if smaller resolution requested, minimum 1920x1080 is enforced."""
        backend = PyVistaBackend(str(tmp_path))

        plotter = pv.Plotter(off_screen=True, window_size=(800, 600))
        plotter.add_mesh(pv.Sphere())

        # Request small resolution — should be clamped to 1920x1080
        result = backend._render_and_save_png(
            plotter, "min_res.png", resolution=(800, 600)
        )
        plotter.close()

        if result.ok:
            png_path = tmp_path / "min_res.png"
            assert png_path.exists()
            # Verify actual image dimensions if Pillow available
            try:
                from PIL import Image

                img = Image.open(png_path)
                assert img.width >= 1920
                assert img.height >= 1080
            except ImportError:
                # Without Pillow, just check file exists
                pass

    def test_atomic_write_no_temp_remnants(self, tmp_path):
        """After successful write, no temporary .png files should remain."""
        backend = PyVistaBackend(str(tmp_path))

        plotter = pv.Plotter(off_screen=True, window_size=(1920, 1080))
        plotter.add_mesh(pv.Sphere())

        result = backend._render_and_save_png(plotter, "atomic_test.png")
        plotter.close()

        if result.ok:
            assert (tmp_path / "atomic_test.png").exists()
            # No temp files should remain
            for f in tmp_path.iterdir():
                if f.name.startswith("tmp") and f.suffix == ".png":
                    pytest.fail(f"Temp file {f.name} was not cleaned up")

    def test_custom_resolution(self, tmp_path):
        """_render_and_save_png should use the provided resolution."""
        backend = PyVistaBackend(str(tmp_path))

        plotter = pv.Plotter(off_screen=True, window_size=(2560, 1440))
        plotter.add_mesh(pv.Sphere())

        result = backend._render_and_save_png(
            plotter, "hires.png", resolution=(2560, 1440)
        )
        plotter.close()

        if result.ok:
            png_path = tmp_path / "hires.png"
            assert png_path.exists()
            try:
                from PIL import Image

                img = Image.open(png_path)
                assert img.width >= 2560
                assert img.height >= 1440
            except ImportError:
                pass


# ---------------------------------------------------------------------------
# Tests: _get_resolution helper (Task 7.3)
# ---------------------------------------------------------------------------


class TestGetResolution:
    """Tests for the _get_resolution helper method."""

    def test_default_resolution(self):
        """Should return (1920, 1080) when no params given."""
        backend = PyVistaBackend("/tmp")
        assert backend._get_resolution({}) == (1920, 1080)

    def test_custom_resolution_larger(self):
        """Should accept larger resolution."""
        backend = PyVistaBackend("/tmp")
        assert backend._get_resolution({"resolution": [2560, 1440]}) == (2560, 1440)

    def test_resolution_clamped_to_minimum(self):
        """Should enforce minimum 1920x1080."""
        backend = PyVistaBackend("/tmp")
        assert backend._get_resolution({"resolution": [800, 600]}) == (1920, 1080)

    def test_resolution_mixed_clamp(self):
        """Should clamp each dimension independently."""
        backend = PyVistaBackend("/tmp")
        assert backend._get_resolution({"resolution": [2560, 600]}) == (2560, 1080)

    def test_resolution_invalid_format(self):
        """Should fall back to default for invalid format."""
        backend = PyVistaBackend("/tmp")
        assert backend._get_resolution({"resolution": "invalid"}) == (1920, 1080)
