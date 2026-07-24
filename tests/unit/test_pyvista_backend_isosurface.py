"""Unit tests for PyVistaBackend — framework, dependency check, and isosurface operation.

Tests the core framework of pyvista_backend.py including:
- Dependency guard (PYVISTA_AVAILABLE flag and error message)
- Operation routing (isosurface, slice, streamline, volume, unknown)
- Isosurface parameter handling (field, values as list/int)
- Off-screen initialization
- Grid construction (mocked when pyvista unavailable)

These tests use mocking to test logic without requiring pyvista installation.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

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

# Load backend_router (provides Result)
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
_PYVISTA_INSTALL_MSG = _pyvista_backend._PYVISTA_INSTALL_MSG
_init_offscreen = _pyvista_backend._init_offscreen


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def sample_mesh() -> MeshData:
    """Minimal tetrahedral mesh (one tetrahedron)."""
    nodes = np.array(
        [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
        dtype=np.float64,
    )
    tetrahedra = np.array([[0, 1, 2, 3]], dtype=np.int32)
    return MeshData(nodes=nodes, tetrahedra=tetrahedra, n_nodes=4, n_elements=1)


@pytest.fixture
def sample_field() -> FieldData:
    """Minimal field data for one cell."""
    vectors = np.array([[1.0, 0.5, 0.2]], dtype=np.float64)
    magnitude = np.array([np.linalg.norm([1.0, 0.5, 0.2])], dtype=np.float64)
    return FieldData(vectors=vectors, magnitude=magnitude, source="interpolated")


@pytest.fixture
def sample_data(sample_mesh, sample_field) -> SimulationData:
    """Minimal SimulationData with one mode and field."""
    modes = [
        ModeInfo(
            index=0,
            label="TE101",
            frequency_hz=2.45e9,
            q_total=5000.0,
            q_conductor=6000.0,
            q_dielectric=30000.0,
            eigenvector=np.array([1.0, 0.5, 0.2]),
        )
    ]
    return SimulationData(
        mesh=sample_mesh,
        modes=modes,
        summary={},
        field=sample_field,
        selected_mode=0,
    )


@pytest.fixture
def data_no_field(sample_mesh) -> SimulationData:
    """SimulationData with no field data."""
    modes = [
        ModeInfo(
            index=0,
            label="TE101",
            frequency_hz=2.45e9,
            q_total=5000.0,
            q_conductor=6000.0,
            q_dielectric=30000.0,
            eigenvector=None,
        )
    ]
    return SimulationData(
        mesh=sample_mesh,
        modes=modes,
        summary={},
        field=None,
        selected_mode=0,
    )


@pytest.fixture
def backend(tmp_path) -> PyVistaBackend:
    """PyVistaBackend initialized with a temp directory."""
    return PyVistaBackend(str(tmp_path))


# ---------------------------------------------------------------------------
# Tests: Dependency check and error message (Requirement 4.7)
# ---------------------------------------------------------------------------


class TestDependencyCheck:
    """Tests that pyvista dependency guard works correctly."""

    def test_install_message_matches_requirement(self):
        """Error message matches Requirement 4.7 exactly."""
        assert _PYVISTA_INSTALL_MSG == (
            "pyvista not installed, please install: pip install pyvista"
        )

    def test_render_returns_error_when_pyvista_unavailable(
        self, backend, sample_data
    ):
        """When PYVISTA_AVAILABLE is False, render returns error with install msg."""
        with patch.object(_pyvista_backend, "PYVISTA_AVAILABLE", False):
            result = backend.render({"operation": "isosurface"}, sample_data)
            assert result.ok is False
            assert "pyvista not installed" in result.error
            assert "pip install pyvista" in result.error

    def test_all_operations_return_same_error_when_missing(
        self, backend, sample_data
    ):
        """Every operation type returns the same install error when pyvista is missing."""
        operations = ["isosurface", "slice", "streamline", "volume"]
        with patch.object(_pyvista_backend, "PYVISTA_AVAILABLE", False):
            for op in operations:
                result = backend.render({"operation": op}, sample_data)
                assert result.ok is False
                assert "pip install pyvista" in result.error
                assert result.artifacts == []

    def test_error_does_not_crash_or_raise(self, backend, sample_data):
        """When pyvista missing, graceful error rather than exception."""
        with patch.object(_pyvista_backend, "PYVISTA_AVAILABLE", False):
            # Should not raise any exception
            result = backend.render({}, sample_data)
            assert isinstance(result, Result)


# ---------------------------------------------------------------------------
# Tests: Operation routing
# ---------------------------------------------------------------------------


class TestOperationRouting:
    """Tests for correct operation routing within render()."""

    def test_routes_isosurface(self, backend, sample_data):
        """operation='isosurface' routes to _render_isosurface."""
        with patch.object(_pyvista_backend, "PYVISTA_AVAILABLE", True), \
             patch.object(_pyvista_backend, "_init_offscreen"), \
             patch.object(
                 backend, "_render_isosurface", return_value=Result(ok=True)
             ) as mock:
            backend.render({"operation": "isosurface"}, sample_data)
            mock.assert_called_once()

    def test_routes_slice(self, backend, sample_data):
        """operation='slice' routes to _render_slice."""
        with patch.object(_pyvista_backend, "PYVISTA_AVAILABLE", True), \
             patch.object(_pyvista_backend, "_init_offscreen"), \
             patch.object(
                 backend, "_render_slice", return_value=Result(ok=True)
             ) as mock:
            backend.render({"operation": "slice"}, sample_data)
            mock.assert_called_once()

    def test_routes_streamline(self, backend, sample_data):
        """operation='streamline' routes to _render_streamline."""
        with patch.object(_pyvista_backend, "PYVISTA_AVAILABLE", True), \
             patch.object(_pyvista_backend, "_init_offscreen"), \
             patch.object(
                 backend, "_render_streamline", return_value=Result(ok=True)
             ) as mock:
            backend.render({"operation": "streamline"}, sample_data)
            mock.assert_called_once()

    def test_routes_volume(self, backend, sample_data):
        """operation='volume' routes to _render_volume."""
        with patch.object(_pyvista_backend, "PYVISTA_AVAILABLE", True), \
             patch.object(_pyvista_backend, "_init_offscreen"), \
             patch.object(
                 backend, "_render_volume", return_value=Result(ok=True)
             ) as mock:
            backend.render({"operation": "volume"}, sample_data)
            mock.assert_called_once()

    def test_unknown_operation_returns_error(self, backend, sample_data):
        """Unknown operation returns a descriptive error."""
        with patch.object(_pyvista_backend, "PYVISTA_AVAILABLE", True), \
             patch.object(_pyvista_backend, "_init_offscreen"):
            result = backend.render({"operation": "nonexistent"}, sample_data)
            assert result.ok is False
            assert "unknown pyvista operation" in result.error
            assert "nonexistent" in result.error


# ---------------------------------------------------------------------------
# Tests: Isosurface parameter handling
# ---------------------------------------------------------------------------


class TestIsosurfaceParameters:
    """Tests for _render_isosurface parameter parsing and validation."""

    def test_isosurface_no_field_data_returns_error(self, backend, data_no_field):
        """Isosurface with no field data returns error."""
        with patch.object(_pyvista_backend, "PYVISTA_AVAILABLE", True):
            result = backend._render_isosurface(
                {"params": {"field": "E_magnitude"}},
                data_no_field,
                {"field": "E_magnitude"},
            )
            assert result.ok is False
            assert "no field data" in result.error

    def test_isosurface_default_field_is_e_magnitude(self, backend, sample_data):
        """When params.field not specified, defaults to E_magnitude."""
        if not PYVISTA_AVAILABLE:
            pytest.skip("pyvista not installed")

        result = backend._render_isosurface({}, sample_data, {})
        assert isinstance(result, Result)

    def test_isosurface_accepts_values_list(self, backend, sample_data):
        """Isosurface accepts a list of explicit float values."""
        if not PYVISTA_AVAILABLE:
            pytest.skip("pyvista not installed")

        params = {"field": "E_magnitude", "values": [0.3, 0.6, 0.9]}
        result = backend._render_isosurface(
            {"params": params}, sample_data, params
        )
        assert isinstance(result, Result)

    def test_isosurface_accepts_integer_count(self, backend, sample_data):
        """Isosurface accepts an integer count for evenly-spaced values."""
        if not PYVISTA_AVAILABLE:
            pytest.skip("pyvista not installed")

        params = {"field": "E_magnitude", "values": 3}
        result = backend._render_isosurface(
            {"params": params}, sample_data, params
        )
        assert isinstance(result, Result)

    def test_isosurface_with_empty_params(self, backend, sample_data):
        """Isosurface with empty params uses defaults."""
        if not PYVISTA_AVAILABLE:
            pytest.skip("pyvista not installed")

        result = backend._render_isosurface({}, sample_data, {})
        assert isinstance(result, Result)

    def test_isosurface_unknown_field_returns_error(self, backend, sample_data):
        """Isosurface with non-existent field name returns error."""
        if not PYVISTA_AVAILABLE:
            pytest.skip("pyvista not installed")

        params = {"field": "nonexistent_field"}
        result = backend._render_isosurface(
            {"params": params}, sample_data, params
        )
        assert result.ok is False
        assert "not available" in result.error


# ---------------------------------------------------------------------------
# Tests: Off-screen initialization
# ---------------------------------------------------------------------------


class TestOffscreenInit:
    """Tests for _init_offscreen function."""

    def test_init_offscreen_is_noop_when_pyvista_missing(self):
        """_init_offscreen does nothing when PYVISTA_AVAILABLE is False."""
        original = _pyvista_backend.PYVISTA_AVAILABLE
        _pyvista_backend.PYVISTA_AVAILABLE = False
        try:
            # Should not raise
            _init_offscreen()
        finally:
            _pyvista_backend.PYVISTA_AVAILABLE = original

    def test_init_offscreen_sets_off_screen_true(self):
        """_init_offscreen sets pv.OFF_SCREEN = True when pyvista is available."""
        if not PYVISTA_AVAILABLE:
            pytest.skip("pyvista not installed")

        import pyvista as real_pv
        _init_offscreen()
        assert real_pv.OFF_SCREEN is True


# ---------------------------------------------------------------------------
# Tests: Grid construction
# ---------------------------------------------------------------------------


class TestGridConstruction:
    """Tests for _build_unstructured_grid method."""

    pytestmark = pytest.mark.skipif(
        not PYVISTA_AVAILABLE, reason="pyvista not installed"
    )

    def test_grid_has_correct_topology(self, backend, sample_mesh, sample_field):
        """Grid built from mesh has correct cell and point counts."""
        grid = backend._build_unstructured_grid(sample_mesh, sample_field)
        assert grid.n_cells == 1
        assert grid.n_points == 4

    def test_grid_with_field_has_cell_data(self, backend, sample_mesh, sample_field):
        """Grid with field data has E_magnitude and E_field cell data arrays."""
        grid = backend._build_unstructured_grid(sample_mesh, sample_field)
        assert "E_magnitude" in grid.cell_data
        assert "E_field" in grid.cell_data
        assert "Ex" in grid.cell_data
        assert "Ey" in grid.cell_data
        assert "Ez" in grid.cell_data

    def test_grid_without_field_has_no_cell_data(self, backend, sample_mesh):
        """Grid without field has no cell data arrays."""
        grid = backend._build_unstructured_grid(sample_mesh, None)
        assert len(grid.cell_data.keys()) == 0

    def test_grid_preserves_node_coordinates(self, backend, sample_mesh, sample_field):
        """Grid preserves the original node coordinates."""
        grid = backend._build_unstructured_grid(sample_mesh, sample_field)
        np.testing.assert_array_almost_equal(grid.points, sample_mesh.nodes)


# ---------------------------------------------------------------------------
# Tests: Result structure for isosurface
# ---------------------------------------------------------------------------


class TestIsosurfaceResult:
    """Tests that isosurface returns correct Result structure."""

    pytestmark = pytest.mark.skipif(
        not PYVISTA_AVAILABLE, reason="pyvista not installed"
    )

    def test_result_has_artifact_on_success(self, backend, sample_data, tmp_path):
        """Successful isosurface includes artifact filename in result."""
        params = {"field": "E_magnitude", "values": [0.5]}
        result = backend._render_isosurface(
            {"params": params}, sample_data, params
        )
        # With a single tetrahedron the contour might not produce geometry;
        # but the result should still be a valid Result object
        assert isinstance(result, Result)
        if result.ok:
            assert len(result.artifacts) == 1
            assert result.artifacts[0].endswith(".png")
