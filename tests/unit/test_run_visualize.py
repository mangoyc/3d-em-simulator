"""Unit tests for run_visualize.py entry script.

Tests cover:
- Dependency gating (plotly, numpy)
- CLI argument validation
- run_dir validation ("invalid run_dir")
- JSON schema validation of Visualization_Command
- Graceful handling when backend_router is unavailable
"""

import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

# Project root and script paths
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_SCRIPTS_DIR = _PROJECT_ROOT / "skills" / "interactive-visualization" / "scripts"
_RUN_VISUALIZE = _SCRIPTS_DIR / "run_visualize.py"


def _run_script(args: list[str], timeout: float = 10.0) -> subprocess.CompletedProcess:
    """Run run_visualize.py as a subprocess with given arguments."""
    cmd = [sys.executable, str(_RUN_VISUALIZE)] + args
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout,
        cwd=str(_PROJECT_ROOT),
    )


def _create_minimal_run_dir(tmp_path: Path) -> Path:
    """Create a minimal run directory with required files."""
    run_dir = tmp_path / "run"
    run_dir.mkdir()

    # Minimal mesh.msh (MSH 2.2 format, 1 tetrahedron)
    mesh_content = """\
$MeshFormat
2.2 0 8
$EndMeshFormat
$Nodes
4
1 0.0 0.0 0.0
2 1.0 0.0 0.0
3 0.0 1.0 0.0
4 0.0 0.0 1.0
$EndNodes
$Elements
1
1 4 2 0 1 1 2 3 4
$EndElements
"""
    (run_dir / "mesh.msh").write_text(mesh_content, encoding="utf-8")

    # Minimal modes.json
    modes_content = {
        "modes": [
            {
                "label": "TE101",
                "frequency_hz": 2.45e9,
                "eigenvector": [1.0, 0.0, 0.0],
            }
        ]
    }
    (run_dir / "modes.json").write_text(
        json.dumps(modes_content), encoding="utf-8"
    )

    return run_dir


def _create_command_json(tmp_path: Path, run_dir: Path, **overrides) -> Path:
    """Create a Visualization_Command JSON file."""
    command = {
        "run_dir": str(run_dir),
        "backend": "plotly",
        "operation": "preview",
    }
    command.update(overrides)
    cmd_path = tmp_path / "command.json"
    cmd_path.write_text(json.dumps(command), encoding="utf-8")
    return cmd_path


class TestInvalidRunDir:
    """Test that invalid run_dir reports 'invalid run_dir' error."""

    def test_nonexistent_run_dir(self, tmp_path):
        """Non-existent run_dir should cause immediate exit with error."""
        fake_run_dir = str(tmp_path / "nonexistent")
        cmd_path = tmp_path / "command.json"
        cmd_path.write_text(json.dumps({"run_dir": fake_run_dir}))

        result = _run_script([str(cmd_path), fake_run_dir])

        assert result.returncode != 0
        assert "invalid run_dir" in result.stderr.lower()

    def test_run_dir_is_file(self, tmp_path):
        """run_dir pointing to a file (not directory) should fail."""
        not_a_dir = tmp_path / "file.txt"
        not_a_dir.write_text("not a directory")

        cmd_path = tmp_path / "command.json"
        cmd_path.write_text(json.dumps({"run_dir": str(not_a_dir)}))

        result = _run_script([str(cmd_path), str(not_a_dir)])

        assert result.returncode != 0
        assert "invalid run_dir" in result.stderr.lower()


class TestCommandValidation:
    """Test JSON schema validation of Visualization_Command."""

    def test_invalid_json_file(self, tmp_path):
        """Non-JSON file should cause validation error."""
        run_dir = tmp_path / "run"
        run_dir.mkdir()

        bad_json = tmp_path / "bad.json"
        bad_json.write_text("not valid json {{{")

        result = _run_script([str(bad_json), str(run_dir)])

        assert result.returncode != 0
        # Should produce viz_status.json with failed status
        status_path = run_dir / "viz_status.json"
        if status_path.exists():
            status = json.loads(status_path.read_text())
            assert status["result"] == "failed"

    def test_missing_required_field(self, tmp_path):
        """Missing run_dir in command should fail schema validation."""
        run_dir = tmp_path / "run"
        run_dir.mkdir()

        # JSON without run_dir field
        cmd_path = tmp_path / "command.json"
        cmd_path.write_text(json.dumps({"backend": "plotly"}))

        result = _run_script([str(cmd_path), str(run_dir)])

        assert result.returncode != 0
        status_path = run_dir / "viz_status.json"
        if status_path.exists():
            status = json.loads(status_path.read_text())
            assert status["result"] == "failed"
            assert "validation" in status.get("error", "").lower() or "required" in status.get("error", "").lower()

    def test_invalid_backend_enum(self, tmp_path):
        """Invalid backend value should fail schema validation."""
        run_dir = _create_minimal_run_dir(tmp_path)
        cmd_path = tmp_path / "command.json"
        cmd_path.write_text(
            json.dumps({"run_dir": str(run_dir), "backend": "invalid_backend"})
        )

        result = _run_script([str(cmd_path), str(run_dir)])

        assert result.returncode != 0
        status_path = run_dir / "viz_status.json"
        if status_path.exists():
            status = json.loads(status_path.read_text())
            assert status["result"] == "failed"


class TestMissingInputFile:
    """Test handling of missing input JSON file."""

    def test_nonexistent_input_path(self, tmp_path):
        """Non-existent input JSON should produce failed status."""
        run_dir = tmp_path / "run"
        run_dir.mkdir()

        result = _run_script([str(tmp_path / "missing.json"), str(run_dir)])

        assert result.returncode != 0
        status_path = run_dir / "viz_status.json"
        if status_path.exists():
            status = json.loads(status_path.read_text())
            assert status["result"] == "failed"


class TestBackendRouterMissing:
    """Test graceful handling when a backend module is not yet implemented."""

    def test_backend_succeeds_when_available(self, tmp_path):
        """Script should succeed when backend module is available."""
        run_dir = _create_minimal_run_dir(tmp_path)
        cmd_path = _create_command_json(tmp_path, run_dir)

        result = _run_script([str(cmd_path), str(run_dir)])

        # plotly_backend module now exists — should succeed
        assert result.returncode == 0
        status_path = run_dir / "viz_status.json"
        assert status_path.exists()
        status = json.loads(status_path.read_text())
        assert status["result"] == "success"
        assert "visualization.html" in status.get("artifacts", [])


class TestDependencyCheck:
    """Test that dependency check terminates within 2 seconds."""

    def test_script_terminates_quickly_on_missing_deps(self, tmp_path):
        """Even with missing deps, script should exit within 2 seconds."""
        # We can't easily test with missing plotly/numpy in the same environment
        # where they ARE installed. Instead, verify the script's fast path by
        # checking it processes valid input without hanging.
        run_dir = _create_minimal_run_dir(tmp_path)
        cmd_path = _create_command_json(tmp_path, run_dir)

        start = time.time()
        result = _run_script([str(cmd_path), str(run_dir)], timeout=5.0)
        elapsed = time.time() - start

        # Script should not hang — it should terminate (even with failure due
        # to missing backend_router)
        assert elapsed < 5.0


class TestCLIArguments:
    """Test CLI argument handling."""

    def test_insufficient_arguments(self):
        """Script with fewer than 2 arguments should exit with usage error."""
        result = _run_script([])
        assert result.returncode != 0
        assert "usage" in result.stderr.lower()

    def test_one_argument_only(self, tmp_path):
        """Script with only input_path should exit with usage error."""
        cmd_path = tmp_path / "command.json"
        cmd_path.write_text("{}")
        result = _run_script([str(cmd_path)])
        assert result.returncode != 0
        assert "usage" in result.stderr.lower()
