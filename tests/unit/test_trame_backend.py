"""Unit tests for the TrameBackend module.

Tests port probing, dependency checking, and subprocess launching.
Port probing tests use only sockets and don't require trame installed.
"""

from __future__ import annotations

import importlib.util
import socket
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

# ---------------------------------------------------------------------------
# Import trame_backend and data_loader via importlib (hyphenated directory)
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

# Load backend_router (dependency of trame_backend)
_br_spec = importlib.util.spec_from_file_location(
    "backend_router", _SCRIPTS_DIR / "backend_router.py"
)
_backend_router = importlib.util.module_from_spec(_br_spec)
sys.modules["backend_router"] = _backend_router
_br_spec.loader.exec_module(_backend_router)

Result = _backend_router.Result

# Load trame_backend
_tb_spec = importlib.util.spec_from_file_location(
    "trame_backend", _SCRIPTS_DIR / "trame_backend.py"
)
_trame_backend = importlib.util.module_from_spec(_tb_spec)
sys.modules["trame_backend"] = _trame_backend
_tb_spec.loader.exec_module(_trame_backend)

TrameBackend = _trame_backend.TrameBackend
_check_trame_installed = _trame_backend._check_trame_installed


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def sample_data() -> SimulationData:
    """Minimal SimulationData for trame backend tests."""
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
def backend(tmp_path) -> TrameBackend:
    """TrameBackend initialized with a temp directory."""
    return TrameBackend(str(tmp_path))


# ---------------------------------------------------------------------------
# Port probing tests (no trame dependency needed)
# ---------------------------------------------------------------------------


class TestPortProbing:
    """Tests for _find_available_port and _is_port_available."""

    def test_finds_first_available_port(self, backend):
        """When start port is free, returns that port immediately."""
        # Use a high port that is very likely free
        port = 59000
        result = backend._find_available_port(port)
        assert result == port

    def test_skips_occupied_port(self, backend):
        """When start port is occupied, finds the next free one."""
        port = 59010
        # Occupy the first port
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("127.0.0.1", port))
            sock.listen(1)

            result = backend._find_available_port(port)
            # Should skip port and return port+1
            assert result == port + 1

    def test_skips_multiple_occupied_ports(self, backend):
        """When first several ports are occupied, finds the first free one."""
        base_port = 59020
        sockets = []
        try:
            # Occupy ports 0, 1, 2
            for offset in range(3):
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                s.bind(("127.0.0.1", base_port + offset))
                s.listen(1)
                sockets.append(s)

            result = backend._find_available_port(base_port)
            assert result == base_port + 3
        finally:
            for s in sockets:
                s.close()

    def test_all_ports_occupied_returns_none(self, backend):
        """When all 11 ports in range are occupied, returns None."""
        base_port = 59030
        sockets = []
        try:
            # Occupy all 11 ports (port through port+10)
            for offset in range(11):
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                s.bind(("127.0.0.1", base_port + offset))
                s.listen(1)
                sockets.append(s)

            result = backend._find_available_port(base_port)
            assert result is None
        finally:
            for s in sockets:
                s.close()

    def test_is_port_available_free_port(self, backend):
        """A free port should return True."""
        # Use a high port unlikely to be in use
        assert backend._is_port_available(59050) is True

    def test_is_port_available_occupied_port(self, backend):
        """An occupied port should return False."""
        port = 59051
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("127.0.0.1", port))
            sock.listen(1)

            assert backend._is_port_available(port) is False

    def test_probe_range_is_11_ports(self, backend):
        """Port probe range should cover exactly 11 ports (port to port+10)."""
        assert backend.PORT_PROBE_RANGE == 10
        # The range is inclusive: start_port + 0 through start_port + 10


# ---------------------------------------------------------------------------
# Dependency check tests
# ---------------------------------------------------------------------------


class TestDependencyCheck:
    """Tests for trame dependency checking."""

    def test_trame_missing_returns_error(self, backend, sample_data):
        """When trame is not installed, start returns descriptive error."""
        command = {"backend": "trame", "operation": "start_server"}
        with patch.object(
            _trame_backend, "_check_trame_installed", return_value=False
        ):
            result = backend.start(command, sample_data)
            assert result.ok is False
            assert "trame not installed" in result.error
            assert "pip install trame trame-vtk trame-vuetify" in result.error

    def test_trame_installed_proceeds(self, backend, sample_data):
        """When trame is installed, start does not return dependency error."""
        command = {"backend": "trame", "operation": "start_server", "params": {"port": 59060}}
        with patch.object(
            _trame_backend, "_check_trame_installed", return_value=True
        ), patch.object(backend, "_launch_server") as mock_launch:
            mock_proc = MagicMock()
            mock_proc.pid = 12345
            mock_launch.return_value = mock_proc

            result = backend.start(command, sample_data)
            assert result.ok is True
            assert "trame not installed" not in (result.error or "")


# ---------------------------------------------------------------------------
# Start method integration tests
# ---------------------------------------------------------------------------


class TestTrameBackendStart:
    """Tests for the start method overall flow."""

    def test_success_returns_url_and_pid(self, backend, sample_data):
        """Successful start returns server URL and process PID."""
        command = {"params": {"port": 59070}}
        with patch.object(
            _trame_backend, "_check_trame_installed", return_value=True
        ), patch.object(backend, "_launch_server") as mock_launch:
            mock_proc = MagicMock()
            mock_proc.pid = 99999
            mock_launch.return_value = mock_proc

            result = backend.start(command, sample_data)
            assert result.ok is True
            assert result.server_url == "http://localhost:59070"
            assert result.pid == 99999

    def test_no_port_in_params_defaults_to_8080(self, backend, sample_data):
        """When no port specified, defaults to 8080."""
        command = {}
        with patch.object(
            _trame_backend, "_check_trame_installed", return_value=True
        ), patch.object(backend, "_find_available_port", return_value=8080) as mock_find, \
            patch.object(backend, "_launch_server") as mock_launch:
            mock_proc = MagicMock()
            mock_proc.pid = 11111
            mock_launch.return_value = mock_proc

            result = backend.start(command, sample_data)
            mock_find.assert_called_once_with(8080)
            assert result.server_url == "http://localhost:8080"

    def test_all_ports_occupied_returns_error(self, backend, sample_data):
        """When no port is available, returns proper error."""
        command = {"params": {"port": 59080}}
        with patch.object(
            _trame_backend, "_check_trame_installed", return_value=True
        ), patch.object(backend, "_find_available_port", return_value=None):
            result = backend.start(command, sample_data)
            assert result.ok is False
            assert result.error == "no available port in range"

    def test_uses_found_port_not_requested_port(self, backend, sample_data):
        """When start port is occupied, uses the found available port."""
        command = {"params": {"port": 59090}}
        with patch.object(
            _trame_backend, "_check_trame_installed", return_value=True
        ), patch.object(backend, "_find_available_port", return_value=59093) as mock_find, \
            patch.object(backend, "_launch_server") as mock_launch:
            mock_proc = MagicMock()
            mock_proc.pid = 22222
            mock_launch.return_value = mock_proc

            result = backend.start(command, sample_data)
            mock_find.assert_called_once_with(59090)
            mock_launch.assert_called_once_with(59093, sample_data)
            assert result.server_url == "http://localhost:59093"

    def test_params_none_defaults_port(self, backend, sample_data):
        """When params is None in command, port defaults to 8080."""
        command = {"params": None}
        with patch.object(
            _trame_backend, "_check_trame_installed", return_value=True
        ), patch.object(backend, "_find_available_port", return_value=8080) as mock_find, \
            patch.object(backend, "_launch_server") as mock_launch:
            mock_proc = MagicMock()
            mock_proc.pid = 33333
            mock_launch.return_value = mock_proc

            backend.start(command, sample_data)
            mock_find.assert_called_once_with(8080)


# ---------------------------------------------------------------------------
# Launch server tests
# ---------------------------------------------------------------------------


class TestLaunchServer:
    """Tests for the _launch_server subprocess invocation."""

    def test_launch_calls_popen_with_correct_args(self, backend, sample_data):
        """_launch_server invokes subprocess.Popen with the app script and args."""
        port = 8080
        with patch("subprocess.Popen") as mock_popen:
            mock_proc = MagicMock()
            mock_proc.pid = 44444
            mock_popen.return_value = mock_proc

            result = backend._launch_server(port, sample_data)

            assert result.pid == 44444
            call_args = mock_popen.call_args
            cmd = call_args[0][0]

            # Verify command structure
            assert sys.executable in cmd[0] or "python" in cmd[0].lower()
            assert "--run-dir" in cmd
            assert str(backend.run_dir) in cmd
            assert "--port" in cmd
            assert "8080" in cmd
            # sample_data has selected_mode=0
            assert "--mode-index" in cmd
            assert "0" in cmd

    def test_launch_uses_devnull_for_io(self, backend, sample_data):
        """_launch_server redirects stdin/stdout/stderr to DEVNULL."""
        import subprocess

        port = 9090
        with patch("subprocess.Popen") as mock_popen:
            mock_proc = MagicMock()
            mock_proc.pid = 55555
            mock_popen.return_value = mock_proc

            backend._launch_server(port, sample_data)

            call_kwargs = mock_popen.call_args[1]
            assert call_kwargs["stdin"] == subprocess.DEVNULL
            assert call_kwargs["stdout"] == subprocess.DEVNULL
            assert call_kwargs["stderr"] == subprocess.DEVNULL

    def test_launch_starts_new_session(self, backend, sample_data):
        """_launch_server uses start_new_session=True for detachment."""
        port = 9091
        with patch("subprocess.Popen") as mock_popen:
            mock_proc = MagicMock()
            mock_proc.pid = 66666
            mock_popen.return_value = mock_proc

            backend._launch_server(port, sample_data)

            call_kwargs = mock_popen.call_args[1]
            assert call_kwargs["start_new_session"] is True

    def test_launch_without_selected_mode(self, tmp_path):
        """When selected_mode is None, --mode-index is not passed."""
        data = SimulationData(
            mesh=MeshData(
                nodes=np.array([[0, 0, 0]], dtype=np.float64),
                tetrahedra=np.array([[0, 0, 0, 0]], dtype=np.int32),
                n_nodes=1,
                n_elements=1,
            ),
            modes=[],
            summary={},
            field=None,
            selected_mode=None,
        )
        backend = TrameBackend(str(tmp_path))

        with patch("subprocess.Popen") as mock_popen:
            mock_proc = MagicMock()
            mock_proc.pid = 77777
            mock_popen.return_value = mock_proc

            backend._launch_server(8080, data)

            cmd = mock_popen.call_args[0][0]
            assert "--mode-index" not in cmd
