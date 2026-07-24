"""_trame_api.py - trame JSON API controller.

Provides a TrameController class that enables programmatic control of a running
trame visualization server via JSON commands. The controller communicates with
the trame app through a command file that the app can poll, and also provides
direct process management for graceful shutdown.

Supported JSON API commands:
- set_mode: Switch the active visualization mode
- set_slice: Configure the slice plane (normal + origin)
- set_isosurface: Set isosurface field and threshold value
- set_camera: Set camera position and focal point
- set_field_component: Change the displayed field component (Ex/Ey/Ez/|E|)
- screenshot: Capture current view to a PNG file

Requirements addressed:
- 9.5: JSON API for LLM-driven programmatic control
- 9.6: SIGINT / stop_server graceful shutdown within 5 seconds
"""

from __future__ import annotations

import json
import os
import signal
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

# Support both package-relative and direct imports
try:
    from .backend_router import Result
except ImportError:
    from backend_router import Result


# Valid JSON API actions
VALID_ACTIONS = frozenset([
    "set_mode",
    "set_slice",
    "set_isosurface",
    "set_camera",
    "set_field_component",
    "screenshot",
    "toggle_arrows",
    "set_arrows",
    "export_video",
])

# Timeout for graceful shutdown (seconds)
SHUTDOWN_TIMEOUT_S = 5.0

# Command file name written to run_dir for the trame app to poll
COMMAND_FILE_NAME = "_trame_commands.json"


class TrameController:
    """Programmatic controller for a running trame visualization server.

    Provides two modes of interaction:
    1. File-based command dispatch: Writes JSON commands to a known file path
       that the trame app polls and executes.
    2. Process management: Sends signals to the trame subprocess for graceful
       shutdown.

    Args:
        pid: Process ID of the running trame server subprocess.
        run_dir: Path to the simulation run directory (where command files are written).
    """

    def __init__(self, pid: int, run_dir: str):
        self.pid = pid
        self.run_dir = Path(run_dir)
        self._command_file = self.run_dir / COMMAND_FILE_NAME

    def dispatch(self, action: str, params: Optional[Dict[str, Any]] = None) -> Result:
        """Dispatch a JSON API command to the trame server.

        Validates the action name, constructs a command object, and writes it
        to the command file for the trame app to process.

        Args:
            action: One of the valid API actions (set_mode, set_slice, etc.).
            params: Action-specific parameters dictionary.

        Returns:
            Result indicating success (command written) or failure (invalid action).
        """
        if action not in VALID_ACTIONS:
            return Result(
                ok=False,
                error=f"unknown action: {action}. Valid actions: {sorted(VALID_ACTIONS)}",
            )

        # Validate action-specific parameters
        validation_error = self._validate_params(action, params)
        if validation_error:
            return Result(ok=False, error=validation_error)

        command = {
            "action": action,
            "params": params or {},
            "timestamp": time.time(),
        }

        try:
            self._write_command(command)
        except OSError as exc:
            return Result(ok=False, error=f"failed to write command file: {exc}")

        artifacts = []
        if action == "screenshot":
            filename = (params or {}).get("filename", "screenshot.png")
            artifacts.append(filename)

        return Result(ok=True, artifacts=artifacts)

    def stop(self) -> Result:
        """Gracefully stop the trame server process.

        Sends SIGINT (Unix) or SIGTERM (Windows) to the server process and
        waits up to SHUTDOWN_TIMEOUT_S seconds for it to terminate. If the
        process doesn't terminate within the timeout, sends SIGKILL (Unix)
        or calls TerminateProcess (Windows) to force termination.

        Returns:
            Result indicating whether shutdown was successful. The result is
            successful if the process is no longer running after this call.
        """
        if not self._is_process_alive():
            return Result(ok=True, artifacts=[])

        # Send graceful termination signal
        try:
            self._send_stop_signal()
        except OSError as exc:
            return Result(ok=False, error=f"failed to send stop signal: {exc}")

        # Wait for process to exit
        if self._wait_for_exit(SHUTDOWN_TIMEOUT_S):
            # Clean up command file if it exists
            self._cleanup_command_file()
            return Result(ok=True, artifacts=[])

        # Process didn't exit gracefully — force kill
        try:
            self._force_kill()
        except OSError as exc:
            return Result(
                ok=False,
                error=f"graceful shutdown timed out and force kill failed: {exc}",
            )

        # Verify it's actually dead
        if self._wait_for_exit(1.0):
            self._cleanup_command_file()
            return Result(ok=True, artifacts=[])

        return Result(
            ok=False,
            error="process did not terminate after force kill",
        )

    # ------------------------------------------------------------------
    # Internal methods
    # ------------------------------------------------------------------

    def _validate_params(self, action: str, params: Optional[Dict[str, Any]]) -> Optional[str]:
        """Validate action-specific parameters.

        Args:
            action: The API action name.
            params: Parameters dictionary to validate.

        Returns:
            Error string if validation fails, None if params are valid.
        """
        params = params or {}

        if action == "set_mode":
            if "mode" not in params:
                return "set_mode requires 'mode' parameter"

        elif action == "set_slice":
            if "normal" not in params or "origin" not in params:
                return "set_slice requires 'normal' and 'origin' parameters"
            normal = params["normal"]
            origin = params["origin"]
            if not (isinstance(normal, (list, tuple)) and len(normal) == 3):
                return "set_slice 'normal' must be a 3-element array"
            if not (isinstance(origin, (list, tuple)) and len(origin) == 3):
                return "set_slice 'origin' must be a 3-element array"

        elif action == "set_isosurface":
            if "field" not in params or "value" not in params:
                return "set_isosurface requires 'field' and 'value' parameters"

        elif action == "set_camera":
            if "position" not in params or "focal_point" not in params:
                return "set_camera requires 'position' and 'focal_point' parameters"
            pos = params["position"]
            fp = params["focal_point"]
            if not (isinstance(pos, (list, tuple)) and len(pos) == 3):
                return "set_camera 'position' must be a 3-element array"
            if not (isinstance(fp, (list, tuple)) and len(fp) == 3):
                return "set_camera 'focal_point' must be a 3-element array"

        elif action == "set_field_component":
            if "component" not in params:
                return "set_field_component requires 'component' parameter"
            valid_components = {"Ex", "Ey", "Ez", "|E|"}
            if params["component"] not in valid_components:
                return f"set_field_component 'component' must be one of {sorted(valid_components)}"

        elif action == "screenshot":
            # filename is optional, defaults to "screenshot.png"
            pass

        elif action in ("toggle_arrows", "set_arrows"):
            # 'visible' is optional (defaults to True)
            visible = params.get("visible", True)
            if not isinstance(visible, bool):
                return "toggle_arrows/set_arrows 'visible' must be a boolean"

        elif action == "export_video":
            # fps is optional (defaults to 25)
            if "fps" in params and not isinstance(params["fps"], (int, float)):
                return "export_video 'fps' must be a number"

        return None

    def _write_command(self, command: Dict[str, Any]) -> None:
        """Write a command to the command file atomically.

        Appends to an existing command queue or creates a new one.
        Uses atomic write (write to temp then rename) to avoid partial reads.

        Args:
            command: Command dictionary to write.
        """
        # Read existing commands if file exists
        commands: List[Dict[str, Any]] = []
        if self._command_file.exists():
            try:
                content = self._command_file.read_text(encoding="utf-8")
                data = json.loads(content)
                if isinstance(data, list):
                    commands = data
            except (json.JSONDecodeError, OSError):
                # Corrupted file, start fresh
                commands = []

        commands.append(command)

        # Atomic write
        tmp_path = self._command_file.with_suffix(".tmp")
        tmp_path.write_text(
            json.dumps(commands, indent=2), encoding="utf-8"
        )
        os.replace(str(tmp_path), str(self._command_file))

    def _is_process_alive(self) -> bool:
        """Check if the process with self.pid is still running.

        Returns:
            True if the process is alive, False otherwise.
        """
        try:
            if sys.platform == "win32":
                import ctypes
                kernel32 = ctypes.windll.kernel32
                PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
                STILL_ACTIVE = 259  # STATUS_PENDING

                handle = kernel32.OpenProcess(
                    PROCESS_QUERY_LIMITED_INFORMATION, False, self.pid
                )
                if handle == 0:
                    return False

                try:
                    exit_code = ctypes.c_ulong()
                    if kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                        return exit_code.value == STILL_ACTIVE
                    return False
                finally:
                    kernel32.CloseHandle(handle)
            else:
                # On Unix, signal 0 checks existence without sending a signal
                os.kill(self.pid, 0)
                return True
        except (OSError, ProcessLookupError):
            return False

    def _send_stop_signal(self) -> None:
        """Send the appropriate stop signal to the trame server process.

        On Unix: sends SIGINT for graceful trame shutdown.
        On Windows: uses taskkill /F since Python processes don't handle
        WM_CLOSE gracefully. The trame app should register atexit handlers
        for cleanup.
        """
        if sys.platform == "win32":
            import subprocess as _sp
            _sp.run(
                ["taskkill", "/F", "/PID", str(self.pid)],
                stdout=_sp.DEVNULL,
                stderr=_sp.DEVNULL,
            )
        else:
            os.kill(self.pid, signal.SIGINT)

    def _force_kill(self) -> None:
        """Force-kill the process (SIGKILL on Unix, taskkill /F on Windows)."""
        if sys.platform == "win32":
            import subprocess as _sp
            _sp.run(
                ["taskkill", "/F", "/PID", str(self.pid)],
                stdout=_sp.DEVNULL,
                stderr=_sp.DEVNULL,
            )
        else:
            os.kill(self.pid, signal.SIGKILL)

    def _wait_for_exit(self, timeout_s: float) -> bool:
        """Wait up to timeout_s seconds for the process to exit.

        Polls at 100ms intervals to check if the process has terminated.

        Args:
            timeout_s: Maximum time to wait in seconds.

        Returns:
            True if the process exited within the timeout, False otherwise.
        """
        poll_interval = 0.1
        elapsed = 0.0
        while elapsed < timeout_s:
            if not self._is_process_alive():
                return True
            time.sleep(poll_interval)
            elapsed += poll_interval
        return not self._is_process_alive()

    def _cleanup_command_file(self) -> None:
        """Remove the command file if it exists."""
        try:
            if self._command_file.exists():
                self._command_file.unlink()
        except OSError:
            pass
