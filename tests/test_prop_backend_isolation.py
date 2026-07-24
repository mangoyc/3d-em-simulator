"""Property-based test: Backend Availability Isolation.

**Validates: Requirements 4.7, 8.2, 8.5, 8.6**

Property 2: Backend Availability Isolation
For any Visualization_Command targeting a specific backend, if that backend's
dependencies are missing, the error SHALL only affect that backend; other
backends with satisfied dependencies SHALL remain functional for subsequent
commands.

Strategy:
- Generate random dependency availability combinations (plotly/pyvista/trame).
- Generate random command sequences targeting different backends.
- Mock `check_dependency` to simulate dependency availability states.
- Mock actual backend implementations since we're testing isolation, not rendering.
- Verify that:
  (a) A command targeting an unavailable backend returns an error with install instructions.
  (b) A command targeting an available backend still succeeds (ok=True).
  (c) Errors from one backend don't propagate to other backends.

Testing framework: Hypothesis + pytest
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from hypothesis import given, settings, assume
from hypothesis import strategies as st

# Ensure project root is on sys.path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# Add the scripts directory for direct imports (hyphenated dir name)
scripts_dir = project_root / "skills" / "interactive-visualization" / "scripts"
sys.path.insert(0, str(scripts_dir))

from backend_router import BackendRouter, Result, _INSTALL_MESSAGES
from data_loader import FieldData, MeshData, ModeInfo, SimulationData


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

# Strategy for dependency availability: dict mapping package name -> bool
dependency_availability_st = st.fixed_dictionaries(
    {
        "plotly": st.booleans(),
        "pyvista": st.booleans(),
        "trame": st.booleans(),
    }
)

# Backends and their corresponding operations for testing
BACKEND_OPERATIONS = {
    "plotly": ["preview"],
    "pyvista": ["isosurface", "slice", "streamline", "volume"],
    "trame": ["start_server"],
}


# Strategy for a single command targeting a specific backend
def command_for_backend(backend: str) -> st.SearchStrategy:
    """Generate a command dict targeting the given backend."""
    operations = BACKEND_OPERATIONS[backend]
    return st.fixed_dictionaries(
        {
            "backend": st.just(backend),
            "operation": st.sampled_from(operations),
        }
    )


# Strategy for a sequence of commands with mixed backends
command_sequence_st = st.lists(
    st.one_of(
        command_for_backend("plotly"),
        command_for_backend("pyvista"),
        command_for_backend("trame"),
    ),
    min_size=2,
    max_size=10,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def make_mock_data() -> SimulationData:
    """Create minimal valid SimulationData for testing."""
    nodes = np.array(
        [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
        dtype=np.float64,
    )
    tetrahedra = np.array([[0, 1, 2, 3]], dtype=np.int32)
    mesh = MeshData(nodes=nodes, tetrahedra=tetrahedra, n_nodes=4, n_elements=1)

    modes = [
        ModeInfo(
            index=0,
            label="TE101",
            frequency_hz=2.45e9,
            q_total=5000.0,
            q_conductor=6000.0,
            q_dielectric=30000.0,
            eigenvector=np.array([1.0, 0.0, 0.0], dtype=np.float64),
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


def make_dependency_checker(availability: dict):
    """Create a mock check_dependency function based on availability dict."""

    def mock_check(name: str) -> bool:
        return availability.get(name, False)

    return mock_check


def make_successful_result() -> Result:
    """Create a successful Result for mocked backend calls."""
    return Result(ok=True, artifacts=["test_output.html"])


# ---------------------------------------------------------------------------
# Property Tests
# ---------------------------------------------------------------------------


@given(
    dep_availability=dependency_availability_st,
    commands=command_sequence_st,
)
@settings(max_examples=200, deadline=None)
def test_backend_isolation_property(dep_availability, commands):
    """Property: unavailable backend errors don't affect other backends.

    For any combination of dependency availability and command sequence:
    - Commands to an unavailable backend return ok=False with install message
    - Commands to an available backend return ok=True
    - Processing one command never affects the outcome of another
    """
    available_backends = {k for k, v in dep_availability.items() if v}
    unavailable_backends = {k for k, v in dep_availability.items() if not v}

    data = make_mock_data()
    router = BackendRouter(run_dir="/tmp/test_run")

    mock_check = make_dependency_checker(dep_availability)

    # Mock successful backend implementations
    mock_plotly_backend = MagicMock()
    mock_plotly_backend.render.return_value = make_successful_result()

    mock_pyvista_backend = MagicMock()
    mock_pyvista_backend.render.return_value = make_successful_result()

    mock_trame_backend = MagicMock()
    mock_trame_backend.start.return_value = Result(
        ok=True, artifacts=[], server_url="http://localhost:8080", pid=12345
    )

    with patch(
        "backend_router.check_dependency",
        side_effect=mock_check,
    ), patch(
        "plotly_backend.PlotlyBackend",
        return_value=mock_plotly_backend,
    ), patch(
        "pyvista_backend.PyVistaBackend",
        return_value=mock_pyvista_backend,
    ), patch(
        "trame_backend.TrameBackend",
        return_value=mock_trame_backend,
    ):
        results = []
        for cmd in commands:
            result = router.execute(cmd, data)
            results.append((cmd, result))

        # Verify isolation properties
        for cmd, result in results:
            backend = cmd["backend"]

            if backend in unavailable_backends:
                # (a) Unavailable backend → error with install instructions
                assert result.ok is False, (
                    f"Backend '{backend}' is unavailable but returned ok=True"
                )
                assert result.error is not None, (
                    f"Backend '{backend}' is unavailable but has no error message"
                )
                # Error should mention install instructions
                assert "not installed" in result.error, (
                    f"Backend '{backend}' error should mention 'not installed': "
                    f"{result.error}"
                )
            elif backend in available_backends:
                # (b) Available backend → should succeed (ok=True)
                assert result.ok is True, (
                    f"Backend '{backend}' is available but returned ok=False "
                    f"with error: {result.error}"
                )


@given(
    dep_availability=dependency_availability_st,
)
@settings(max_examples=100, deadline=None)
def test_unavailable_backend_returns_correct_install_message(dep_availability):
    """Property: each unavailable backend returns its specific install message.

    When a backend's dependency is missing, the error message SHALL contain
    the correct pip install instructions for that specific backend only.
    """
    unavailable_backends = {k for k, v in dep_availability.items() if not v}
    assume(len(unavailable_backends) > 0)

    data = make_mock_data()
    router = BackendRouter(run_dir="/tmp/test_run")
    mock_check = make_dependency_checker(dep_availability)

    with patch(
        "backend_router.check_dependency",
        side_effect=mock_check,
    ):
        for backend in unavailable_backends:
            # Pick a representative command for this backend
            if backend == "plotly":
                cmd = {"backend": "plotly", "operation": "preview"}
            elif backend == "pyvista":
                cmd = {"backend": "pyvista", "operation": "isosurface"}
            else:  # trame
                cmd = {"backend": "trame", "operation": "start_server"}

            result = router.execute(cmd, data)

            assert result.ok is False, (
                f"Backend '{backend}' is unavailable but returned ok=True"
            )
            # Verify the specific install message
            expected_msg = _INSTALL_MESSAGES.get(backend)
            if expected_msg is not None:
                assert result.error == expected_msg, (
                    f"Expected error '{expected_msg}' for backend '{backend}', "
                    f"got '{result.error}'"
                )


@given(
    dep_availability=dependency_availability_st,
)
@settings(max_examples=100, deadline=None)
def test_available_backend_not_affected_by_missing_others(dep_availability):
    """Property: available backends work regardless of other backends' status.

    (c) The error from one missing backend doesn't propagate to affect other
    backends. If a backend has its dependencies satisfied, executing a command
    against it SHALL succeed (ok=True), regardless of what other dependencies
    are missing.
    """
    available_backends = {k for k, v in dep_availability.items() if v}
    unavailable_backends = {k for k, v in dep_availability.items() if not v}

    # Need at least one available backend and one unavailable backend
    assume(len(available_backends) > 0 and len(unavailable_backends) > 0)

    data = make_mock_data()
    router = BackendRouter(run_dir="/tmp/test_run")
    mock_check = make_dependency_checker(dep_availability)

    # Mock successful backend implementations
    mock_plotly_backend = MagicMock()
    mock_plotly_backend.render.return_value = make_successful_result()

    mock_pyvista_backend = MagicMock()
    mock_pyvista_backend.render.return_value = make_successful_result()

    mock_trame_backend = MagicMock()
    mock_trame_backend.start.return_value = Result(
        ok=True, artifacts=[], server_url="http://localhost:8080", pid=12345
    )

    with patch(
        "backend_router.check_dependency",
        side_effect=mock_check,
    ), patch(
        "plotly_backend.PlotlyBackend",
        return_value=mock_plotly_backend,
    ), patch(
        "pyvista_backend.PyVistaBackend",
        return_value=mock_pyvista_backend,
    ), patch(
        "trame_backend.TrameBackend",
        return_value=mock_trame_backend,
    ):
        # First, execute commands on unavailable backends (should fail)
        for backend in unavailable_backends:
            if backend == "plotly":
                cmd = {"backend": "plotly", "operation": "preview"}
            elif backend == "pyvista":
                cmd = {"backend": "pyvista", "operation": "isosurface"}
            else:
                cmd = {"backend": "trame", "operation": "start_server"}

            fail_result = router.execute(cmd, data)
            assert fail_result.ok is False

        # Then, execute commands on available backends — they MUST still work
        for backend in available_backends:
            if backend == "plotly":
                cmd = {"backend": "plotly", "operation": "preview"}
            elif backend == "pyvista":
                cmd = {"backend": "pyvista", "operation": "isosurface"}
            else:
                cmd = {"backend": "trame", "operation": "start_server"}

            result = router.execute(cmd, data)
            assert result.ok is True, (
                f"Backend '{backend}' should work but got error: {result.error}. "
                f"Unavailable backends were: {unavailable_backends}"
            )
