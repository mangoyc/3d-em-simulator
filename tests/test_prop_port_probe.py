"""Property-based test: Port Probe Determinism.

**Validates: Requirements 9.8**

Property 5: Port Probe Determinism
For any set of occupied ports in the range [port, port+10], the trame server
SHALL select the first available port in ascending order; if all 11 ports are
occupied, it SHALL report "no available port in range" error.

Testing framework: Hypothesis + pytest
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest
from hypothesis import given, settings, assume
from hypothesis import strategies as st

# Ensure project root is on sys.path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# Also add the scripts directory for relative imports
scripts_dir = project_root / "skills" / "interactive-visualization" / "scripts"
sys.path.insert(0, str(scripts_dir))

from trame_backend import TrameBackend
from backend_router import Result


# Strategy: generate a subset of port offsets (0..10) that are occupied
occupied_offsets_strategy = st.frozensets(st.integers(min_value=0, max_value=10))

# Strategy: generate a start port in a reasonable range
start_port_strategy = st.integers(min_value=1024, max_value=60000)


@given(
    occupied_offsets=occupied_offsets_strategy,
    start_port=start_port_strategy,
)
@settings(max_examples=200)
def test_find_available_port_returns_first_free(
    occupied_offsets: frozenset, start_port: int
) -> None:
    """Property: _find_available_port returns the first (lowest offset) available
    port, or None if all 11 ports are occupied.

    **Validates: Requirements 9.8**
    """
    backend = TrameBackend(run_dir="/tmp/test")

    # Mock _is_port_available: returns False for occupied ports, True otherwise
    def mock_is_port_available(port: int) -> bool:
        offset = port - start_port
        return offset not in occupied_offsets

    with patch.object(backend, "_is_port_available", side_effect=mock_is_port_available):
        result = backend._find_available_port(start_port)

    # Determine expected result
    all_offsets = set(range(11))  # 0..10 inclusive (PORT_PROBE_RANGE + 1 = 11 ports)
    free_offsets = all_offsets - occupied_offsets

    if not free_offsets:
        # All ports occupied → should return None
        assert result is None, (
            f"Expected None when all ports occupied, got {result}. "
            f"Occupied offsets: {sorted(occupied_offsets)}"
        )
    else:
        # Should return start_port + min(free_offsets)
        expected_port = start_port + min(free_offsets)
        assert result == expected_port, (
            f"Expected first free port {expected_port} (offset {min(free_offsets)}), "
            f"got {result}. Occupied offsets: {sorted(occupied_offsets)}, "
            f"Free offsets: {sorted(free_offsets)}"
        )


@given(start_port=start_port_strategy)
@settings(max_examples=50)
def test_start_reports_error_when_all_ports_occupied(start_port: int) -> None:
    """Property: when all 11 ports are occupied, start() returns
    Result(ok=False, error="no available port in range").

    **Validates: Requirements 9.8**
    """
    backend = TrameBackend(run_dir="/tmp/test")

    # All ports occupied
    def mock_is_port_available(port: int) -> bool:
        return False

    # Mock trame as installed so we get past the dependency check
    with patch("trame_backend._check_trame_installed", return_value=True), \
         patch.object(backend, "_is_port_available", side_effect=mock_is_port_available):

        # Build a minimal command dict with port parameter
        command = {"params": {"port": start_port}}
        # SimulationData is required but won't be reached due to port failure
        mock_data = MagicMock()

        result = backend.start(command, mock_data)

    assert result.ok is False
    assert result.error == "no available port in range"
