"""Unit tests for _trame_app.py - the trame Web visualization application.

Since trame, pyvista, and trame-vtk may not be installed in the test environment,
these tests focus on verifiable structural aspects:
- File exists and is syntactically valid Python
- CLI argument parsing works correctly
- Helper functions that don't require trame imports
- Expected module structure (argparse setup, main function, etc.)

For tests requiring trame/pyvista, pytest.importorskip is used.
"""

import importlib.util
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

# Import the _trame_app module via importlib (hyphenated directory)
_SCRIPTS_DIR = (
    Path(__file__).resolve().parents[2]
    / "skills"
    / "interactive-visualization"
    / "scripts"
)

# Pre-register data_loader so _trame_app can import it
_spec_dl = importlib.util.spec_from_file_location(
    "data_loader", _SCRIPTS_DIR / "data_loader.py"
)
_data_loader = importlib.util.module_from_spec(_spec_dl)
sys.modules["data_loader"] = _data_loader
_spec_dl.loader.exec_module(_data_loader)

# Load _trame_app module (just parse_args and helpers, not main)
_spec_app = importlib.util.spec_from_file_location(
    "_trame_app", _SCRIPTS_DIR / "_trame_app.py"
)
_trame_app = importlib.util.module_from_spec(_spec_app)
sys.modules["_trame_app"] = _trame_app
_spec_app.loader.exec_module(_trame_app)

parse_args = _trame_app.parse_args
_get_active_field_name = _trame_app._get_active_field_name
_compute_phase_rotated_field = _trame_app._compute_phase_rotated_field

MeshData = _data_loader.MeshData
ModeInfo = _data_loader.ModeInfo
FieldData = _data_loader.FieldData
SimulationData = _data_loader.SimulationData


class TestFileStructure:
    """Test that the _trame_app.py file has expected structure."""

    def test_file_exists(self):
        """_trame_app.py should exist in the scripts directory."""
        assert (_SCRIPTS_DIR / "_trame_app.py").exists()

    def test_module_has_main_function(self):
        """Module should expose a main() function."""
        assert hasattr(_trame_app, "main")
        assert callable(_trame_app.main)

    def test_module_has_parse_args(self):
        """Module should expose a parse_args() function."""
        assert hasattr(_trame_app, "parse_args")
        assert callable(_trame_app.parse_args)

    def test_module_has_build_pyvista_mesh(self):
        """Module should expose _build_pyvista_mesh helper."""
        assert hasattr(_trame_app, "_build_pyvista_mesh")
        assert callable(_trame_app._build_pyvista_mesh)

    def test_module_has_get_active_field_name(self):
        """Module should expose _get_active_field_name helper."""
        assert hasattr(_trame_app, "_get_active_field_name")
        assert callable(_trame_app._get_active_field_name)

    def test_module_has_compute_phase_rotated_field(self):
        """Module should expose _compute_phase_rotated_field helper."""
        assert hasattr(_trame_app, "_compute_phase_rotated_field")
        assert callable(_trame_app._compute_phase_rotated_field)


class TestParseArgs:
    """Test CLI argument parsing."""

    def test_run_dir_required(self):
        """--run-dir is a required argument."""
        with pytest.raises(SystemExit):
            parse_args([])

    def test_run_dir_parsed(self):
        """--run-dir should be correctly parsed."""
        args = parse_args(["--run-dir", "/some/path"])
        assert args.run_dir == "/some/path"

    def test_default_port(self):
        """Default port should be 8080."""
        args = parse_args(["--run-dir", "/tmp/run"])
        assert args.port == 8080

    def test_custom_port(self):
        """--port should accept custom integer values."""
        args = parse_args(["--run-dir", "/tmp/run", "--port", "9090"])
        assert args.port == 9090

    def test_port_is_integer(self):
        """Port value should be parsed as integer."""
        args = parse_args(["--run-dir", "/tmp/run", "--port", "3000"])
        assert isinstance(args.port, int)

    def test_invalid_port_type_raises(self):
        """Non-integer port should cause an error."""
        with pytest.raises(SystemExit):
            parse_args(["--run-dir", "/tmp/run", "--port", "not_a_number"])


class TestGetActiveFieldName:
    """Test the field name resolution helper."""

    def test_mode_and_component(self):
        """Should return 'component_mode' format."""
        result = _get_active_field_name("TE101", "Ex")
        assert result == "Ex_TE101"

    def test_magnitude_component(self):
        """Should work with |E| component."""
        result = _get_active_field_name("TM010", "|E|")
        assert result == "|E|_TM010"

    def test_empty_mode_returns_default(self):
        """Empty mode should return default '|E|'."""
        result = _get_active_field_name("", "|E|")
        assert result == "|E|"

    def test_none_mode_returns_default(self):
        """None mode should return default '|E|'."""
        result = _get_active_field_name(None, "|E|")
        assert result == "|E|"

    def test_empty_component_returns_default(self):
        """Empty component should return default '|E|'."""
        result = _get_active_field_name("TE101", "")
        assert result == "|E|"


class TestComputePhaseRotatedField:
    """Test mode shape animation phase rotation computation."""

    def _make_sim_data_with_mode(self):
        """Create minimal simulation data with one mode."""
        nodes = np.array(
            [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=np.float64
        )
        tets = np.array([[0, 1, 2, 3]], dtype=np.int32)
        mesh = MeshData(nodes=nodes, tetrahedra=tets, n_nodes=4, n_elements=1)

        # eigenvector for 1 element * 3 components = 3 values
        eigvec = np.array([1.0, 0.0, 0.0], dtype=np.float64)
        mode = ModeInfo(
            index=0,
            label="TE101",
            frequency_hz=2.4e9,
            q_total=None,
            q_conductor=None,
            q_dielectric=None,
            eigenvector=eigvec,
        )
        return SimulationData(
            mesh=mesh, modes=[mode], summary={}, field=None, selected_mode=0
        )

    def test_phase_zero_returns_original_magnitude(self):
        """At phase=0, cos(0)=1, so magnitude equals original."""
        data = self._make_sim_data_with_mode()
        result = _compute_phase_rotated_field(data, "TE101", 0.0)
        assert result is not None
        # Original field is [1, 0, 0], magnitude = 1.0
        np.testing.assert_allclose(result, [1.0], atol=1e-10)

    def test_phase_90_returns_zero_magnitude(self):
        """At phase=90, cos(90)=0, so magnitude is zero."""
        data = self._make_sim_data_with_mode()
        result = _compute_phase_rotated_field(data, "TE101", 90.0)
        assert result is not None
        np.testing.assert_allclose(result, [0.0], atol=1e-10)

    def test_phase_180_returns_original_magnitude(self):
        """At phase=180, cos(180)=-1, magnitude equals original."""
        data = self._make_sim_data_with_mode()
        result = _compute_phase_rotated_field(data, "TE101", 180.0)
        assert result is not None
        np.testing.assert_allclose(result, [1.0], atol=1e-10)

    def test_nonexistent_mode_returns_none(self):
        """Non-existent mode label should return None."""
        data = self._make_sim_data_with_mode()
        result = _compute_phase_rotated_field(data, "NONEXIST", 0.0)
        assert result is None

    def test_mode_without_eigenvector_returns_none(self):
        """Mode without eigenvector should return None."""
        nodes = np.array(
            [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=np.float64
        )
        tets = np.array([[0, 1, 2, 3]], dtype=np.int32)
        mesh = MeshData(nodes=nodes, tetrahedra=tets, n_nodes=4, n_elements=1)
        mode = ModeInfo(
            index=0,
            label="TE101",
            frequency_hz=2.4e9,
            q_total=None,
            q_conductor=None,
            q_dielectric=None,
            eigenvector=None,
        )
        data = SimulationData(
            mesh=mesh, modes=[mode], summary={}, field=None, selected_mode=0
        )
        result = _compute_phase_rotated_field(data, "TE101", 0.0)
        assert result is None

    def test_phase_45_correct_scaling(self):
        """At phase=45, magnitude should be cos(45) * original."""
        data = self._make_sim_data_with_mode()
        result = _compute_phase_rotated_field(data, "TE101", 45.0)
        assert result is not None
        import math

        expected = abs(math.cos(math.radians(45.0)))  # ~0.7071
        np.testing.assert_allclose(result, [expected], atol=1e-10)
