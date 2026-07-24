"""Unit tests for the _trame_api.py module (TrameController).

Tests JSON API command dispatch, parameter validation, graceful shutdown,
and command file management.
"""

from __future__ import annotations

import importlib.util
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Import modules from the skills scripts directory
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

# Load backend_router (dependency of _trame_api)
_br_spec = importlib.util.spec_from_file_location(
    "backend_router", _SCRIPTS_DIR / "backend_router.py"
)
_backend_router = importlib.util.module_from_spec(_br_spec)
sys.modules["backend_router"] = _backend_router
_br_spec.loader.exec_module(_backend_router)

Result = _backend_router.Result

# Load _trame_api
_api_spec = importlib.util.spec_from_file_location(
    "_trame_api", _SCRIPTS_DIR / "_trame_api.py"
)
_trame_api = importlib.util.module_from_spec(_api_spec)
sys.modules["_trame_api"] = _trame_api
_api_spec.loader.exec_module(_trame_api)

TrameController = _trame_api.TrameController
VALID_ACTIONS = _trame_api.VALID_ACTIONS
COMMAND_FILE_NAME = _trame_api.COMMAND_FILE_NAME
SHUTDOWN_TIMEOUT_S = _trame_api.SHUTDOWN_TIMEOUT_S

# Load trame_backend (to test stop and dispatch_api methods)
_tb_spec = importlib.util.spec_from_file_location(
    "trame_backend", _SCRIPTS_DIR / "trame_backend.py"
)
_trame_backend = importlib.util.module_from_spec(_tb_spec)
sys.modules["trame_backend"] = _trame_backend
_tb_spec.loader.exec_module(_trame_backend)

TrameBackend = _trame_backend.TrameBackend


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def controller(tmp_path) -> TrameController:
    """TrameController with a fake PID and temp run directory."""
    return TrameController(pid=99999, run_dir=str(tmp_path))


@pytest.fixture
def backend(tmp_path) -> TrameBackend:
    """TrameBackend initialized with a temp directory."""
    return TrameBackend(str(tmp_path))


# ---------------------------------------------------------------------------
# JSON API dispatch tests
# ---------------------------------------------------------------------------


class TestDispatchValidActions:
    """Tests for dispatch with valid action names and parameters."""

    def test_set_mode_success(self, controller):
        """set_mode with valid mode parameter writes command file."""
        result = controller.dispatch("set_mode", {"mode": "TE101"})
        assert result.ok is True
        assert controller._command_file.exists()
        commands = json.loads(controller._command_file.read_text())
        assert len(commands) == 1
        assert commands[0]["action"] == "set_mode"
        assert commands[0]["params"]["mode"] == "TE101"

    def test_set_slice_success(self, controller):
        """set_slice with normal and origin parameters succeeds."""
        params = {"normal": [0, 0, 1], "origin": [0, 0, 0.02]}
        result = controller.dispatch("set_slice", params)
        assert result.ok is True
        commands = json.loads(controller._command_file.read_text())
        assert commands[0]["params"]["normal"] == [0, 0, 1]
        assert commands[0]["params"]["origin"] == [0, 0, 0.02]

    def test_set_isosurface_success(self, controller):
        """set_isosurface with field and value parameters succeeds."""
        params = {"field": "E_magnitude", "value": 0.5}
        result = controller.dispatch("set_isosurface", params)
        assert result.ok is True
        commands = json.loads(controller._command_file.read_text())
        assert commands[0]["params"]["field"] == "E_magnitude"
        assert commands[0]["params"]["value"] == 0.5

    def test_set_camera_success(self, controller):
        """set_camera with position and focal_point parameters succeeds."""
        params = {"position": [0.1, 0.1, 0.1], "focal_point": [0, 0, 0]}
        result = controller.dispatch("set_camera", params)
        assert result.ok is True
        commands = json.loads(controller._command_file.read_text())
        assert commands[0]["params"]["position"] == [0.1, 0.1, 0.1]

    def test_set_field_component_success(self, controller):
        """set_field_component with valid component succeeds."""
        result = controller.dispatch("set_field_component", {"component": "Ez"})
        assert result.ok is True
        commands = json.loads(controller._command_file.read_text())
        assert commands[0]["params"]["component"] == "Ez"

    def test_screenshot_success(self, controller):
        """screenshot with filename produces artifact in result."""
        result = controller.dispatch("screenshot", {"filename": "snap.png"})
        assert result.ok is True
        assert "snap.png" in result.artifacts

    def test_screenshot_default_filename(self, controller):
        """screenshot without filename defaults to screenshot.png."""
        result = controller.dispatch("screenshot", {})
        assert result.ok is True
        assert "screenshot.png" in result.artifacts

    def test_multiple_commands_append(self, controller):
        """Multiple dispatches append to the command file."""
        controller.dispatch("set_mode", {"mode": "TE101"})
        controller.dispatch("set_mode", {"mode": "TM010"})
        commands = json.loads(controller._command_file.read_text())
        assert len(commands) == 2
        assert commands[0]["params"]["mode"] == "TE101"
        assert commands[1]["params"]["mode"] == "TM010"

    def test_command_includes_timestamp(self, controller):
        """Each command includes a timestamp field."""
        t_before = time.time()
        controller.dispatch("set_mode", {"mode": "TE101"})
        t_after = time.time()
        commands = json.loads(controller._command_file.read_text())
        assert t_before <= commands[0]["timestamp"] <= t_after


# ---------------------------------------------------------------------------
# Invalid action and parameter validation tests
# ---------------------------------------------------------------------------


class TestDispatchInvalidActions:
    """Tests for dispatch with invalid actions or parameters."""

    def test_unknown_action_returns_error(self, controller):
        """Unknown action name returns error with list of valid actions."""
        result = controller.dispatch("fly_to_moon", {})
        assert result.ok is False
        assert "unknown action" in result.error
        assert "fly_to_moon" in result.error

    def test_set_mode_missing_mode_param(self, controller):
        """set_mode without 'mode' parameter returns validation error."""
        result = controller.dispatch("set_mode", {})
        assert result.ok is False
        assert "mode" in result.error.lower()

    def test_set_slice_missing_normal(self, controller):
        """set_slice without 'normal' returns validation error."""
        result = controller.dispatch("set_slice", {"origin": [0, 0, 0]})
        assert result.ok is False
        assert "normal" in result.error.lower()

    def test_set_slice_missing_origin(self, controller):
        """set_slice without 'origin' returns validation error."""
        result = controller.dispatch("set_slice", {"normal": [0, 0, 1]})
        assert result.ok is False
        assert "origin" in result.error.lower()

    def test_set_slice_wrong_normal_length(self, controller):
        """set_slice with 2-element normal returns validation error."""
        result = controller.dispatch("set_slice", {"normal": [0, 1], "origin": [0, 0, 0]})
        assert result.ok is False
        assert "3-element" in result.error

    def test_set_isosurface_missing_field(self, controller):
        """set_isosurface without 'field' returns error."""
        result = controller.dispatch("set_isosurface", {"value": 0.5})
        assert result.ok is False
        assert "field" in result.error.lower()

    def test_set_isosurface_missing_value(self, controller):
        """set_isosurface without 'value' returns error."""
        result = controller.dispatch("set_isosurface", {"field": "E_magnitude"})
        assert result.ok is False
        assert "value" in result.error.lower()

    def test_set_camera_missing_position(self, controller):
        """set_camera without 'position' returns error."""
        result = controller.dispatch("set_camera", {"focal_point": [0, 0, 0]})
        assert result.ok is False
        assert "position" in result.error.lower()

    def test_set_camera_wrong_focal_point_length(self, controller):
        """set_camera with 2-element focal_point returns error."""
        result = controller.dispatch(
            "set_camera", {"position": [1, 1, 1], "focal_point": [0, 0]}
        )
        assert result.ok is False
        assert "3-element" in result.error

    def test_set_field_component_missing_component(self, controller):
        """set_field_component without 'component' returns error."""
        result = controller.dispatch("set_field_component", {})
        assert result.ok is False
        assert "component" in result.error.lower()

    def test_set_field_component_invalid_component(self, controller):
        """set_field_component with invalid component name returns error."""
        result = controller.dispatch("set_field_component", {"component": "Bx"})
        assert result.ok is False
        assert "must be one of" in result.error

    def test_dispatch_with_none_params(self, controller):
        """dispatch with None params for action that requires them fails."""
        result = controller.dispatch("set_mode", None)
        assert result.ok is False
        assert "mode" in result.error.lower()


# ---------------------------------------------------------------------------
# Graceful shutdown tests
# ---------------------------------------------------------------------------


class TestGracefulShutdown:
    """Tests for the stop() method (graceful shutdown)."""

    def test_stop_already_dead_process(self, controller):
        """Stopping a process that doesn't exist returns success."""
        # Use a PID that almost certainly doesn't exist
        controller.pid = 2_000_000_000
        result = controller.stop()
        assert result.ok is True

    def test_stop_sends_signal_and_waits(self, tmp_path):
        """stop() sends signal and waits for process to terminate."""
        # Launch a simple subprocess that sleeps
        proc = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(60)"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            controller = TrameController(pid=proc.pid, run_dir=str(tmp_path))
            result = controller.stop()
            assert result.ok is True
            # Process should be dead now
            assert proc.poll() is not None
        finally:
            # Ensure cleanup even if test fails
            if proc.poll() is None:
                proc.kill()
                proc.wait()

    def test_stop_force_kills_unresponsive_process(self, tmp_path):
        """If process ignores SIGINT, stop() force-kills after timeout."""
        if sys.platform == "win32":
            # On Windows SIGTERM already terminates, so this test is
            # effectively the same as the normal stop test
            pytest.skip("Windows SIGTERM always terminates")

        # Launch a process that traps SIGINT
        script = (
            "import signal, time\n"
            "signal.signal(signal.SIGINT, signal.SIG_IGN)\n"
            "time.sleep(60)\n"
        )
        proc = subprocess.Popen(
            [sys.executable, "-c", script],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            controller = TrameController(pid=proc.pid, run_dir=str(tmp_path))
            # Patch timeout to speed up test
            with patch.object(_trame_api, "SHUTDOWN_TIMEOUT_S", 0.5):
                # Re-read in controller (it uses the module-level constant)
                start = time.time()
                result = controller.stop()
                elapsed = time.time() - start

            assert result.ok is True
            assert proc.poll() is not None
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()

    def test_stop_cleans_up_command_file(self, tmp_path):
        """stop() removes the command file after successful shutdown."""
        # Write a fake command file
        cmd_file = tmp_path / COMMAND_FILE_NAME
        cmd_file.write_text('[{"action": "set_mode"}]')

        proc = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(60)"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            controller = TrameController(pid=proc.pid, run_dir=str(tmp_path))
            result = controller.stop()
            assert result.ok is True
            assert not cmd_file.exists()
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()

    def test_stop_within_5_seconds(self, tmp_path):
        """Graceful shutdown completes within 5 seconds."""
        proc = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(60)"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            controller = TrameController(pid=proc.pid, run_dir=str(tmp_path))
            start = time.time()
            result = controller.stop()
            elapsed = time.time() - start
            assert result.ok is True
            assert elapsed < SHUTDOWN_TIMEOUT_S
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


# ---------------------------------------------------------------------------
# TrameBackend.stop() and dispatch_api() integration tests
# ---------------------------------------------------------------------------


class TestTrameBackendStop:
    """Tests for TrameBackend.stop() method."""

    def test_stop_delegates_to_controller(self, tmp_path):
        """TrameBackend.stop() creates a TrameController and calls stop."""
        backend = TrameBackend(str(tmp_path))

        with patch.object(
            _trame_api.TrameController, "stop", return_value=Result(ok=True)
        ) as mock_stop:
            result = backend.stop(pid=12345)
            assert result.ok is True
            mock_stop.assert_called_once()

    def test_stop_with_dead_process_succeeds(self, tmp_path):
        """Stopping a non-existent PID returns success."""
        backend = TrameBackend(str(tmp_path))
        result = backend.stop(pid=2_000_000_000)
        assert result.ok is True


class TestTrameBackendDispatchApi:
    """Tests for TrameBackend.dispatch_api() method."""

    def test_dispatch_stop_server(self, tmp_path):
        """dispatch_api with operation=stop_server calls stop."""
        backend = TrameBackend(str(tmp_path))
        command = {
            "operation": "stop_server",
            "params": {"pid": 2_000_000_000},
        }
        result = backend.dispatch_api(command)
        # PID doesn't exist, so stop returns success (already dead)
        assert result.ok is True

    def test_dispatch_api_missing_pid(self, tmp_path):
        """dispatch_api without pid in params returns error."""
        backend = TrameBackend(str(tmp_path))
        command = {"operation": "set_mode", "params": {"mode": "TE101"}}
        result = backend.dispatch_api(command)
        assert result.ok is False
        assert "pid" in result.error.lower()

    def test_dispatch_api_set_mode(self, tmp_path):
        """dispatch_api routes set_mode to controller dispatch."""
        backend = TrameBackend(str(tmp_path))
        command = {
            "operation": "set_mode",
            "params": {"pid": 12345, "action": "set_mode", "mode": "TE101"},
        }

        with patch.object(
            _trame_api.TrameController,
            "dispatch",
            return_value=Result(ok=True, artifacts=[]),
        ) as mock_dispatch:
            result = backend.dispatch_api(command)
            assert result.ok is True
            mock_dispatch.assert_called_once()
            # Check the action param was passed correctly
            call_args = mock_dispatch.call_args
            assert call_args[0][0] == "set_mode"

    def test_dispatch_api_screenshot(self, tmp_path):
        """dispatch_api routes screenshot action correctly."""
        backend = TrameBackend(str(tmp_path))
        command = {
            "operation": "screenshot",
            "params": {"pid": 12345, "action": "screenshot", "filename": "test.png"},
        }

        with patch.object(
            _trame_api.TrameController,
            "dispatch",
            return_value=Result(ok=True, artifacts=["test.png"]),
        ) as mock_dispatch:
            result = backend.dispatch_api(command)
            assert result.ok is True
            assert "test.png" in result.artifacts


# ---------------------------------------------------------------------------
# Command file management tests
# ---------------------------------------------------------------------------


class TestCommandFileManagement:
    """Tests for atomic command file writing and cleanup."""

    def test_write_creates_file_atomically(self, controller, tmp_path):
        """Command file is written atomically (no .tmp file left over)."""
        controller.dispatch("set_mode", {"mode": "TE101"})
        assert controller._command_file.exists()
        tmp_file = controller._command_file.with_suffix(".tmp")
        assert not tmp_file.exists()

    def test_corrupted_command_file_is_overwritten(self, controller, tmp_path):
        """If existing command file has invalid JSON, a fresh file is created."""
        controller._command_file.write_text("not valid json {{{")
        result = controller.dispatch("set_mode", {"mode": "TE101"})
        assert result.ok is True
        commands = json.loads(controller._command_file.read_text())
        assert len(commands) == 1

    def test_command_file_in_correct_location(self, tmp_path):
        """Command file is created in the run_dir."""
        controller = TrameController(pid=12345, run_dir=str(tmp_path))
        controller.dispatch("set_mode", {"mode": "TE101"})
        expected_path = tmp_path / COMMAND_FILE_NAME
        assert expected_path.exists()


# ---------------------------------------------------------------------------
# VALID_ACTIONS completeness test
# ---------------------------------------------------------------------------


class TestValidActions:
    """Ensure all required API actions are defined."""

    def test_all_required_actions_present(self):
        """All required JSON API actions are in VALID_ACTIONS."""
        required = {
            "set_mode",
            "set_slice",
            "set_isosurface",
            "set_camera",
            "set_field_component",
            "screenshot",
        }
        assert required.issubset(VALID_ACTIONS)

    def test_valid_actions_is_frozen(self):
        """VALID_ACTIONS is immutable."""
        assert isinstance(VALID_ACTIONS, frozenset)
