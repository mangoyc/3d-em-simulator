"""Unit tests for the BackendRouter module.

Tests routing logic, dependency checking, and error handling without
requiring actual pyvista/trame installations.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

# ---------------------------------------------------------------------------
# Import backend_router and data_loader via importlib (hyphenated directory)
# ---------------------------------------------------------------------------

_SCRIPTS_DIR = (
    Path(__file__).resolve().parents[2]
    / "skills"
    / "interactive-visualization"
    / "scripts"
)

# Load data_loader first (dependency of backend_router)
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
VisualizationError = _data_loader.VisualizationError

# Load backend_router
_br_spec = importlib.util.spec_from_file_location(
    "backend_router", _SCRIPTS_DIR / "backend_router.py"
)
_backend_router = importlib.util.module_from_spec(_br_spec)
sys.modules["backend_router"] = _backend_router
_br_spec.loader.exec_module(_backend_router)

BackendRouter = _backend_router.BackendRouter
Result = _backend_router.Result
check_dependency = _backend_router.check_dependency


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def sample_data() -> SimulationData:
    """Minimal SimulationData for routing tests."""
    mesh = MeshData(
        nodes=np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=np.float64),
        tetrahedra=np.array([[0, 1, 2, 3]], dtype=np.int32),
        n_nodes=4,
        n_elements=1,
    )
    modes = [
        ModeInfo(
            index=0,
            label="TE101",
            frequency_hz=2.45e9,
            q_total=5000.0,
            q_conductor=6000.0,
            q_dielectric=30000.0,
            eigenvector=np.array([1.0, 0.0, 0.0]),
        )
    ]
    field = FieldData(
        vectors=np.array([[1.0, 0.0, 0.0]], dtype=np.float64),
        magnitude=np.array([1.0], dtype=np.float64),
        source="interpolated",
    )
    return SimulationData(
        mesh=mesh, modes=modes, summary={}, field=field, selected_mode=0
    )


@pytest.fixture
def router(tmp_path) -> BackendRouter:
    """BackendRouter initialized with a temp directory."""
    return BackendRouter(str(tmp_path))


# ---------------------------------------------------------------------------
# Result dataclass tests
# ---------------------------------------------------------------------------


class TestResult:
    """Tests for the Result dataclass."""

    def test_result_defaults(self):
        r = Result(ok=True)
        assert r.ok is True
        assert r.artifacts == []
        assert r.error is None
        assert r.server_url is None
        assert r.pid is None

    def test_result_with_error(self):
        r = Result(ok=False, error="something failed")
        assert r.ok is False
        assert r.error == "something failed"

    def test_result_with_artifacts(self):
        r = Result(ok=True, artifacts=["visualization.html", "field_TE101.vtu"])
        assert len(r.artifacts) == 2

    def test_result_with_server_info(self):
        r = Result(ok=True, server_url="http://localhost:8080", pid=12345)
        assert r.server_url == "http://localhost:8080"
        assert r.pid == 12345


# ---------------------------------------------------------------------------
# check_dependency tests
# ---------------------------------------------------------------------------


class TestCheckDependency:
    """Tests for the check_dependency utility function."""

    def test_existing_package(self):
        """numpy is always installed in our environment."""
        assert check_dependency("numpy") is True

    def test_missing_package(self):
        """A clearly non-existent package should return False."""
        assert check_dependency("nonexistent_pkg_xyz_12345") is False

    def test_stdlib_package(self):
        """json is always available."""
        assert check_dependency("json") is True


# ---------------------------------------------------------------------------
# BackendRouter.execute routing tests
# ---------------------------------------------------------------------------


class TestBackendRouterRouting:
    """Tests for command routing logic."""

    def test_default_backend_is_plotly(self, router, sample_data):
        """When no backend specified, routes to plotly."""
        command = {}  # no backend, no operation
        with patch.object(router, "_route_plotly", return_value=Result(ok=True)) as mock:
            result = router.execute(command, sample_data)
            mock.assert_called_once_with(command, sample_data)
            assert result.ok is True

    def test_explicit_plotly_backend(self, router, sample_data):
        """Explicit plotly backend routes to plotly."""
        command = {"backend": "plotly", "operation": "preview"}
        with patch.object(router, "_route_plotly", return_value=Result(ok=True)) as mock:
            router.execute(command, sample_data)
            mock.assert_called_once_with(command, sample_data)

    def test_pyvista_backend_routes_to_pyvista(self, router, sample_data):
        """pyvista backend with non-export_vtu operation routes to _route_pyvista."""
        command = {"backend": "pyvista", "operation": "isosurface"}
        with patch.object(
            router, "_route_pyvista", return_value=Result(ok=True)
        ) as mock:
            router.execute(command, sample_data)
            mock.assert_called_once_with(command, sample_data)

    def test_pyvista_export_vtu_routes_to_vtu(self, router, sample_data):
        """pyvista backend with export_vtu operation routes to VTU exporter."""
        command = {"backend": "pyvista", "operation": "export_vtu"}
        with patch.object(router, "_route_vtu", return_value=Result(ok=True)) as mock:
            router.execute(command, sample_data)
            mock.assert_called_once_with(command, sample_data)

    def test_trame_backend_routes_to_trame(self, router, sample_data):
        """trame backend routes to _route_trame."""
        command = {"backend": "trame", "operation": "start_server"}
        with patch.object(router, "_route_trame", return_value=Result(ok=True)) as mock:
            router.execute(command, sample_data)
            mock.assert_called_once_with(command, sample_data)

    def test_unknown_backend_returns_error(self, router, sample_data):
        """An unrecognized backend returns a failure Result."""
        command = {"backend": "unknown_backend"}
        result = router.execute(command, sample_data)
        assert result.ok is False
        assert "unknown backend" in result.error


# ---------------------------------------------------------------------------
# Dependency-missing error handling
# ---------------------------------------------------------------------------


class TestDependencyErrors:
    """Tests that missing dependencies produce correct error messages."""

    def test_pyvista_missing_reports_install_command(self, router, sample_data):
        """When pyvista is not installed, error includes pip install command."""
        command = {"backend": "pyvista", "operation": "slice"}
        with patch.object(
            _backend_router,
            "check_dependency",
            side_effect=lambda name: name != "pyvista",
        ):
            result = router._route_pyvista(command, sample_data)
            assert result.ok is False
            assert "pyvista not installed" in result.error
            assert "pip install pyvista" in result.error

    def test_trame_missing_reports_install_command(self, router, sample_data):
        """When trame is not installed, error includes full install command."""
        command = {"backend": "trame", "operation": "start_server"}
        with patch.object(
            _backend_router,
            "check_dependency",
            side_effect=lambda name: name != "trame",
        ):
            result = router._route_trame(command, sample_data)
            assert result.ok is False
            assert "trame not installed" in result.error
            assert "pip install trame trame-vtk trame-vuetify" in result.error

    def test_plotly_missing_reports_error(self, router, sample_data):
        """When plotly is not installed, plotly route returns error."""
        command = {"backend": "plotly"}
        # Remove cached plotly_backend to prevent fallback import from succeeding
        saved_pb = sys.modules.pop("plotly_backend", None)
        try:
            with patch.object(
                _backend_router, "check_dependency", return_value=False
            ):
                result = router._route_plotly(command, sample_data)
                assert result.ok is False
                assert "plotly not installed" in result.error
        finally:
            if saved_pb is not None:
                sys.modules["plotly_backend"] = saved_pb


# ---------------------------------------------------------------------------
# Backend module not available (ImportError) handling
# ---------------------------------------------------------------------------


class TestModuleNotAvailable:
    """Tests that when backend modules don't exist yet, a clean error is returned."""

    def test_plotly_module_missing(self, router, sample_data):
        """When plotly_backend module not importable, returns descriptive error."""
        command = {"backend": "plotly"}
        # Remove cached plotly_backend to ensure ImportError
        saved_pb = sys.modules.pop("plotly_backend", None)
        try:
            with patch.object(
                _backend_router, "check_dependency", return_value=True
            ), patch.dict(sys.modules, {"plotly_backend": None}):
                result = router._route_plotly(command, sample_data)
                assert result.ok is False
                assert "not available yet" in result.error
        finally:
            if saved_pb is not None:
                sys.modules["plotly_backend"] = saved_pb

    def test_pyvista_module_missing(self, router, sample_data):
        """When pyvista_backend module not importable, returns descriptive error.

        Note: If the pyvista_backend.py file exists, the router will import it
        successfully but the backend will report 'pyvista not installed' since
        pyvista itself is unavailable. This is correct behavior.
        """
        command = {"backend": "pyvista", "operation": "isosurface"}
        # Remove any cached pyvista_backend to ensure ImportError
        saved_pb = sys.modules.pop("pyvista_backend", None)
        try:
            with patch.object(
                _backend_router, "check_dependency", return_value=True
            ):
                result = router._route_pyvista(command, sample_data)
                assert result.ok is False
                # Either "not available yet" (module missing) or "pyvista not installed" (module present but pyvista absent)
                assert "not available" in result.error or "pyvista not installed" in result.error
        finally:
            if saved_pb is not None:
                sys.modules["pyvista_backend"] = saved_pb

    def test_trame_module_missing(self, router, sample_data):
        """When trame_backend module not importable, returns descriptive error."""
        command = {"backend": "trame"}
        # Remove any cached trame_backend to ensure ImportError
        saved_tb = sys.modules.pop("trame_backend", None)
        try:
            with patch.object(
                _backend_router, "check_dependency", return_value=True
            ):
                result = router._route_trame(command, sample_data)
                assert result.ok is False
                assert "not available yet" in result.error
        finally:
            if saved_tb is not None:
                sys.modules["trame_backend"] = saved_tb

    def test_vtu_module_missing(self, router, sample_data):
        """When vtu_exporter module not importable, returns descriptive error."""
        command = {"backend": "pyvista", "operation": "export_vtu"}
        result = router._route_vtu(command, sample_data)
        assert result.ok is False
        assert "not available yet" in result.error


# ---------------------------------------------------------------------------
# Backend isolation (one backend failure doesn't affect others)
# ---------------------------------------------------------------------------


class TestBackendIsolation:
    """Tests that a dependency failure in one backend does not affect others."""

    def test_pyvista_fail_does_not_affect_plotly(self, router, sample_data):
        """Even if pyvista is missing, plotly route can still succeed."""

        def dep_check(name):
            if name == "pyvista":
                return False
            return True

        with patch.object(_backend_router, "check_dependency", side_effect=dep_check):
            # pyvista fails
            pyvista_result = router._route_pyvista(
                {"backend": "pyvista", "operation": "slice"}, sample_data
            )
            assert pyvista_result.ok is False

            # plotly still routes (may succeed or fail at module level, not dependency)
            plotly_result = router._route_plotly({"backend": "plotly"}, sample_data)
            # The error should NOT be about missing dependency
            assert "not installed" not in (plotly_result.error or "")

    def test_trame_fail_does_not_affect_pyvista(self, router, sample_data):
        """Even if trame is missing, pyvista route can still attempt to proceed."""

        def dep_check(name):
            if name == "trame":
                return False
            return True

        with patch.object(_backend_router, "check_dependency", side_effect=dep_check):
            # trame fails
            trame_result = router._route_trame(
                {"backend": "trame", "operation": "start_server"}, sample_data
            )
            assert trame_result.ok is False
            assert "trame not installed" in trame_result.error

            # pyvista routes (fails at module level, not dep level)
            pyvista_result = router._route_pyvista(
                {"backend": "pyvista", "operation": "volume"}, sample_data
            )
            assert "trame" not in (pyvista_result.error or "")
