"""trame_backend.py - trame Web interactive visualization backend.

Launches a trame-based interactive visualization server as a background subprocess.
Provides port probing to find an available port and non-blocking startup so the
skill script can return immediately with the server URL and PID.

Also provides JSON API control dispatch and graceful shutdown via TrameController.

Requirements addressed:
- 8.6: trame missing → report "trame not installed, please install: pip install trame trame-vtk trame-vuetify"
- 9.1: Start server on configurable port (default 8080), return URL
- 9.5: JSON API for LLM-driven programmatic control (via TrameController)
- 9.6: Graceful shutdown within 5 seconds (via stop method)
- 9.7: Background process, does not block skill script return
- 9.8: Port probing port ~ port+10, all occupied → "no available port in range"
"""

from __future__ import annotations

import importlib.util
import socket
import subprocess
import sys
from pathlib import Path
from typing import Optional

# Support both package-relative imports and direct importlib loading
try:
    from .backend_router import Result
    from .data_loader import SimulationData
except ImportError:
    from backend_router import Result
    from data_loader import SimulationData


def _check_trame_installed() -> bool:
    """Check if the trame package is importable without actually importing it."""
    return importlib.util.find_spec("trame") is not None


class TrameBackend:
    """trame Web interactive visualization backend.

    Launches a trame server as a background subprocess. The server renders
    VTK scenes via service-side rendering (OSMesa or GPU) and streams them
    to a browser client.

    The backend:
    1. Checks trame availability (reports install command if missing)
    2. Probes for an available port in range [start_port, start_port+10]
    3. Launches `_trame_app.py` as a background subprocess
    4. Returns immediately with the server URL and PID
    """

    # Maximum number of additional ports to try beyond the start port
    PORT_PROBE_RANGE = 10

    def __init__(self, run_dir: str):
        self.run_dir = Path(run_dir)

    def start(self, command: dict, data: SimulationData) -> Result:
        """Start the trame visualization server.

        Args:
            command: Visualization command dict containing optional params.port.
            data: Loaded simulation data (mesh, modes, field).

        Returns:
            Result with server_url and pid on success, or error message on failure.
        """
        # 1. Dependency check
        if not _check_trame_installed():
            return Result(
                ok=False,
                error="trame not installed, please install: pip install trame trame-vtk trame-vuetify",
            )

        # 2. Determine starting port
        params = command.get("params", {}) or {}
        start_port = int(params.get("port", 8080))

        # 3. Find an available port
        available_port = self._find_available_port(start_port)
        if available_port is None:
            return Result(ok=False, error="no available port in range")

        # 4. Launch server as background subprocess
        proc = self._launch_server(available_port, data)

        return Result(
            ok=True,
            artifacts=[],
            server_url=f"http://localhost:{available_port}",
            pid=proc.pid,
        )

    def stop(self, pid: int) -> Result:
        """Gracefully stop a running trame server.

        Sends SIGINT (Unix) or SIGTERM (Windows) to the subprocess and waits
        up to 5 seconds for it to exit. If it doesn't terminate within the
        timeout, force-kills the process.

        Args:
            pid: Process ID of the trame server to stop.

        Returns:
            Result indicating success or failure of the shutdown.
        """
        from _trame_api import TrameController

        controller = TrameController(pid=pid, run_dir=str(self.run_dir))
        return controller.stop()

    def dispatch_api(self, command: dict) -> Result:
        """Dispatch a JSON API command to a running trame server.

        Routes JSON API actions (set_mode, set_slice, set_isosurface,
        set_camera, set_field_component, screenshot) to the TrameController
        which writes commands for the trame app to poll.

        Also handles the special "stop_server" operation to trigger graceful
        shutdown.

        Args:
            command: Visualization command dict. Must contain:
                - operation: "stop_server" or a valid API action
                - params: Action-specific parameters
                - params.pid: (required) PID of the running trame server

        Returns:
            Result indicating success or failure.
        """
        from _trame_api import TrameController

        params = command.get("params", {}) or {}
        operation = command.get("operation", "")
        pid = params.get("pid")

        if pid is None:
            return Result(ok=False, error="params.pid is required for API control")

        pid = int(pid)

        if operation == "stop_server":
            return self.stop(pid)

        # Route JSON API action
        action = params.get("action", operation)
        action_params = {k: v for k, v in params.items() if k not in ("pid", "action")}

        controller = TrameController(pid=pid, run_dir=str(self.run_dir))
        return controller.dispatch(action, action_params)

    def _find_available_port(self, start_port: int) -> Optional[int]:
        """Find the first available port in [start_port, start_port + PORT_PROBE_RANGE].

        Uses socket.bind to test port availability. Tries each port sequentially
        from start_port through start_port + PORT_PROBE_RANGE (inclusive, 11 ports total).

        Args:
            start_port: First port to try.

        Returns:
            The first available port, or None if all ports are occupied.
        """
        for offset in range(self.PORT_PROBE_RANGE + 1):
            port = start_port + offset
            if self._is_port_available(port):
                return port
        return None

    def _is_port_available(self, port: int) -> bool:
        """Check if a TCP port is available by attempting a connect.

        Uses a connect-based check: tries to connect to the port. If the
        connection is refused, the port is free. If it succeeds or returns
        a different error, the port is occupied.

        Args:
            port: Port number to check.

        Returns:
            True if the port is free (no listener), False if it is occupied.
        """
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.settimeout(0.1)
                result = sock.connect_ex(("127.0.0.1", port))
                # connect_ex returns 0 if connection succeeded (port occupied)
                # Non-zero means connection refused or timed out (port free)
                return result != 0
        except OSError:
            # If we can't even create/use the socket, assume port is not available
            return False

    def _launch_server(self, port: int, data: SimulationData) -> subprocess.Popen:
        """Launch the trame app as a background subprocess.

        The subprocess runs `_trame_app.py` with the run directory and port
        as arguments. It is started in a detached manner so the skill script
        can return immediately.

        Args:
            port: Port for the trame server to listen on.
            data: Simulation data (used to determine what data the app loads).

        Returns:
            The Popen object for the launched subprocess.
        """
        app_script = Path(__file__).parent / "_trame_app.py"

        cmd = [
            sys.executable,
            str(app_script),
            "--run-dir", str(self.run_dir),
            "--port", str(port),
        ]

        # Add mode info if a specific mode is selected
        if data.selected_mode is not None:
            cmd.extend(["--mode-index", str(data.selected_mode)])

        # Launch as a detached background process
        # Use subprocess.DEVNULL for stdin/stdout/stderr so the process
        # doesn't block on I/O and the parent can return immediately.
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )

        return proc
