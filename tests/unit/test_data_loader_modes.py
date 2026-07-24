"""Unit tests for modes, summary, and field loading in data_loader.py."""

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pytest

# Import data_loader from the hyphenated skill directory via importlib
_SCRIPTS_DIR = (
    Path(__file__).resolve().parents[2]
    / "skills"
    / "interactive-visualization"
    / "scripts"
)
_spec = importlib.util.spec_from_file_location("data_loader", _SCRIPTS_DIR / "data_loader.py")
_data_loader = importlib.util.module_from_spec(_spec)
sys.modules["data_loader"] = _data_loader
_spec.loader.exec_module(_data_loader)

DataLoader = _data_loader.DataLoader
ModeInfo = _data_loader.ModeInfo
FieldData = _data_loader.FieldData
SimulationData = _data_loader.SimulationData
VisualizationError = _data_loader.VisualizationError


# ─── Fixtures ───────────────────────────────────────────────────────────────

SAMPLE_MODES_JSON = {
    "modes": [
        {
            "label": "TE101",
            "frequency_hz": 2.45e9,
            "eigenvector": [1.0, 0.0, 0.0, 0.5, 0.5, 0.0],
        },
        {
            "label": "TM010",
            "frequency_hz": 3.12e9,
            "eigenvector": [0.0, 1.0, 0.0, 0.0, 0.0, 1.0],
        },
    ]
}

SAMPLE_SUMMARY_JSON = {
    "modes": [
        {
            "label": "TE101",
            "frequency_hz": 2.45e9,
            "Q_total": 5000.0,
            "Q_conductor": 8000.0,
            "Q_dielectric": 12000.0,
        },
        {
            "label": "TM010",
            "frequency_hz": 3.12e9,
            "Q_total": 3500.0,
            "Q_conductor": 6000.0,
            "Q_dielectric": 9000.0,
        },
    ]
}

SAMPLE_VTK_CONTENT = """\
# vtk DataFile Version 3.0
E-field data
ASCII
DATASET UNSTRUCTURED_GRID
POINTS 4 float
0.0 0.0 0.0
1.0 0.0 0.0
0.0 1.0 0.0
0.0 0.0 1.0
CELLS 2 10
4 0 1 2 3
4 0 1 2 3
CELL_TYPES 2
10
10
CELL_DATA 2
VECTORS E_field float
1.0 2.0 3.0
4.0 5.0 6.0
"""


@pytest.fixture
def tmp_run_dir(tmp_path):
    """Create a temporary run directory."""
    return tmp_path


def write_modes(run_dir: Path, data: dict):
    """Write modes.json to the run directory."""
    (run_dir / "modes.json").write_text(json.dumps(data), encoding="utf-8")


def write_summary(run_dir: Path, data: dict):
    """Write post_summary.json to the run directory."""
    (run_dir / "post_summary.json").write_text(json.dumps(data), encoding="utf-8")


def write_vtk(run_dir: Path, content: str):
    """Write fields.vtk to the run directory."""
    (run_dir / "fields.vtk").write_text(content, encoding="utf-8")


# ─── _load_modes Tests ──────────────────────────────────────────────────────


class TestLoadModes:
    """Tests for _load_modes() method."""

    def test_parse_modes_basic(self, tmp_run_dir):
        """Parse modes.json with two modes."""
        write_modes(tmp_run_dir, SAMPLE_MODES_JSON)
        loader = DataLoader(str(tmp_run_dir))
        modes = loader._load_modes()

        assert len(modes) == 2
        assert all(isinstance(m, ModeInfo) for m in modes)

    def test_mode_indices_sequential(self, tmp_run_dir):
        """Mode indices should be 0-based sequential."""
        write_modes(tmp_run_dir, SAMPLE_MODES_JSON)
        loader = DataLoader(str(tmp_run_dir))
        modes = loader._load_modes()

        assert modes[0].index == 0
        assert modes[1].index == 1

    def test_mode_labels_correct(self, tmp_run_dir):
        """Mode labels should match JSON content."""
        write_modes(tmp_run_dir, SAMPLE_MODES_JSON)
        loader = DataLoader(str(tmp_run_dir))
        modes = loader._load_modes()

        assert modes[0].label == "TE101"
        assert modes[1].label == "TM010"

    def test_mode_frequencies_correct(self, tmp_run_dir):
        """Mode frequencies should be parsed as float."""
        write_modes(tmp_run_dir, SAMPLE_MODES_JSON)
        loader = DataLoader(str(tmp_run_dir))
        modes = loader._load_modes()

        assert modes[0].frequency_hz == 2.45e9
        assert modes[1].frequency_hz == 3.12e9

    def test_mode_eigenvectors_as_numpy(self, tmp_run_dir):
        """Eigenvectors should be converted to numpy float64 arrays."""
        write_modes(tmp_run_dir, SAMPLE_MODES_JSON)
        loader = DataLoader(str(tmp_run_dir))
        modes = loader._load_modes()

        assert isinstance(modes[0].eigenvector, np.ndarray)
        assert modes[0].eigenvector.dtype == np.float64
        np.testing.assert_array_almost_equal(
            modes[0].eigenvector, [1.0, 0.0, 0.0, 0.5, 0.5, 0.0]
        )

    def test_mode_no_eigenvector(self, tmp_run_dir):
        """Mode without eigenvector field should have None."""
        data = {"modes": [{"label": "TE101", "frequency_hz": 1e9}]}
        write_modes(tmp_run_dir, data)
        loader = DataLoader(str(tmp_run_dir))
        modes = loader._load_modes()

        assert modes[0].eigenvector is None

    def test_mode_default_label(self, tmp_run_dir):
        """Mode without label field should get default label."""
        data = {"modes": [{"frequency_hz": 1e9}]}
        write_modes(tmp_run_dir, data)
        loader = DataLoader(str(tmp_run_dir))
        modes = loader._load_modes()

        assert modes[0].label == "mode_0"

    def test_modes_q_values_initially_none(self, tmp_run_dir):
        """Q values should be None after _load_modes (before summary enrichment)."""
        write_modes(tmp_run_dir, SAMPLE_MODES_JSON)
        loader = DataLoader(str(tmp_run_dir))
        modes = loader._load_modes()

        for mode in modes:
            assert mode.q_total is None
            assert mode.q_conductor is None
            assert mode.q_dielectric is None

    def test_empty_modes_array(self, tmp_run_dir):
        """Empty modes array should return empty list."""
        data = {"modes": []}
        write_modes(tmp_run_dir, data)
        loader = DataLoader(str(tmp_run_dir))
        modes = loader._load_modes()

        assert modes == []

    def test_missing_modes_json_raises_error(self, tmp_run_dir):
        """Missing modes.json should raise VisualizationError."""
        loader = DataLoader(str(tmp_run_dir))
        with pytest.raises(VisualizationError, match="modes.json not found"):
            loader._load_modes()


# ─── _load_summary Tests ────────────────────────────────────────────────────


class TestLoadSummary:
    """Tests for _load_summary() method."""

    def test_parse_summary_returns_dict(self, tmp_run_dir):
        """Should return the raw JSON dict."""
        write_summary(tmp_run_dir, SAMPLE_SUMMARY_JSON)
        loader = DataLoader(str(tmp_run_dir))
        summary = loader._load_summary()

        assert isinstance(summary, dict)
        assert "modes" in summary
        assert len(summary["modes"]) == 2

    def test_missing_summary_returns_empty_dict(self, tmp_run_dir):
        """Missing post_summary.json should return empty dict (not error)."""
        loader = DataLoader(str(tmp_run_dir))
        summary = loader._load_summary()

        assert summary == {}

    def test_summary_enriches_modes_q_values(self, tmp_run_dir):
        """When modes are provided, should enrich them with Q values."""
        write_modes(tmp_run_dir, SAMPLE_MODES_JSON)
        write_summary(tmp_run_dir, SAMPLE_SUMMARY_JSON)
        loader = DataLoader(str(tmp_run_dir))

        modes = loader._load_modes()
        summary = loader._load_summary(modes)

        assert modes[0].q_total == 5000.0
        assert modes[0].q_conductor == 8000.0
        assert modes[0].q_dielectric == 12000.0
        assert modes[1].q_total == 3500.0
        assert modes[1].q_conductor == 6000.0
        assert modes[1].q_dielectric == 9000.0

    def test_summary_partial_match(self, tmp_run_dir):
        """Only matching labels should get enriched."""
        partial_summary = {
            "modes": [
                {
                    "label": "TE101",
                    "frequency_hz": 2.45e9,
                    "Q_total": 5000.0,
                    "Q_conductor": 8000.0,
                    "Q_dielectric": 12000.0,
                }
            ]
        }
        write_modes(tmp_run_dir, SAMPLE_MODES_JSON)
        write_summary(tmp_run_dir, partial_summary)
        loader = DataLoader(str(tmp_run_dir))

        modes = loader._load_modes()
        loader._load_summary(modes)

        # TE101 is enriched
        assert modes[0].q_total == 5000.0
        # TM010 has no match in summary, stays None
        assert modes[1].q_total is None

    def test_summary_without_modes_arg(self, tmp_run_dir):
        """Calling without modes arg still returns the dict."""
        write_summary(tmp_run_dir, SAMPLE_SUMMARY_JSON)
        loader = DataLoader(str(tmp_run_dir))
        summary = loader._load_summary(None)

        assert "modes" in summary


# ─── _load_field Tests ──────────────────────────────────────────────────────


class TestLoadField:
    """Tests for _load_field() method."""

    def test_missing_vtk_returns_none(self, tmp_run_dir):
        """Missing fields.vtk should return None (optional file)."""
        loader = DataLoader(str(tmp_run_dir))
        field = loader._load_field()

        assert field is None

    def test_parse_vtk_basic(self, tmp_run_dir):
        """Parse a simple VTK legacy file with CELL_DATA VECTORS."""
        write_vtk(tmp_run_dir, SAMPLE_VTK_CONTENT)
        loader = DataLoader(str(tmp_run_dir))
        field = loader._load_field()

        assert field is not None
        assert isinstance(field, FieldData)
        assert field.source == "vtk"

    def test_vtk_vectors_shape(self, tmp_run_dir):
        """Vectors should have shape (n_cells, 3)."""
        write_vtk(tmp_run_dir, SAMPLE_VTK_CONTENT)
        loader = DataLoader(str(tmp_run_dir))
        field = loader._load_field()

        assert field.vectors.shape == (2, 3)
        assert field.vectors.dtype == np.float64

    def test_vtk_vectors_values(self, tmp_run_dir):
        """Vector values should match the VTK file content."""
        write_vtk(tmp_run_dir, SAMPLE_VTK_CONTENT)
        loader = DataLoader(str(tmp_run_dir))
        field = loader._load_field()

        np.testing.assert_array_almost_equal(field.vectors[0], [1.0, 2.0, 3.0])
        np.testing.assert_array_almost_equal(field.vectors[1], [4.0, 5.0, 6.0])

    def test_vtk_magnitude_computed(self, tmp_run_dir):
        """Magnitude should be the L2 norm of each vector."""
        write_vtk(tmp_run_dir, SAMPLE_VTK_CONTENT)
        loader = DataLoader(str(tmp_run_dir))
        field = loader._load_field()

        expected_mag_0 = np.sqrt(1.0**2 + 2.0**2 + 3.0**2)
        expected_mag_1 = np.sqrt(4.0**2 + 5.0**2 + 6.0**2)
        np.testing.assert_almost_equal(field.magnitude[0], expected_mag_0)
        np.testing.assert_almost_equal(field.magnitude[1], expected_mag_1)

    def test_vtk_empty_file(self, tmp_run_dir):
        """Empty fields.vtk should return None."""
        write_vtk(tmp_run_dir, "")
        loader = DataLoader(str(tmp_run_dir))
        field = loader._load_field()

        assert field is None

    def test_vtk_no_vectors_section(self, tmp_run_dir):
        """VTK file without VECTORS should return None."""
        content = """\
# vtk DataFile Version 3.0
header
ASCII
DATASET UNSTRUCTURED_GRID
POINTS 4 float
0.0 0.0 0.0
1.0 0.0 0.0
0.0 1.0 0.0
0.0 0.0 1.0
CELL_DATA 1
SCALARS pressure float 1
LOOKUP_TABLE default
100.0
"""
        write_vtk(tmp_run_dir, content)
        loader = DataLoader(str(tmp_run_dir))
        field = loader._load_field()

        assert field is None

    def test_vtk_multiple_vectors_per_line(self, tmp_run_dir):
        """VTK file with multiple triplets on one line."""
        content = """\
# vtk DataFile Version 3.0
E-field
ASCII
DATASET UNSTRUCTURED_GRID
POINTS 4 float
0.0 0.0 0.0
1.0 0.0 0.0
0.0 1.0 0.0
0.0 0.0 1.0
CELLS 2 10
4 0 1 2 3
4 0 1 2 3
CELL_TYPES 2
10
10
CELL_DATA 2
VECTORS E_field float
1.0 2.0 3.0 4.0 5.0 6.0
"""
        write_vtk(tmp_run_dir, content)
        loader = DataLoader(str(tmp_run_dir))
        field = loader._load_field()

        assert field is not None
        assert field.vectors.shape == (2, 3)
        np.testing.assert_array_almost_equal(field.vectors[0], [1.0, 2.0, 3.0])
        np.testing.assert_array_almost_equal(field.vectors[1], [4.0, 5.0, 6.0])


# ─── Integration: load() method ────────────────────────────────────────────


class TestLoadIntegration:
    """Integration tests for the full load() method with modes/summary/field."""

    SAMPLE_MSH = """\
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
2
1 4 0 1 2 3 4
2 4 0 1 2 3 4
$EndElements
"""

    def _setup_run_dir(self, tmp_run_dir):
        """Set up a complete run directory with mesh, modes, and summary."""
        (tmp_run_dir / "mesh.msh").write_text(self.SAMPLE_MSH, encoding="utf-8")
        write_modes(tmp_run_dir, SAMPLE_MODES_JSON)
        write_summary(tmp_run_dir, SAMPLE_SUMMARY_JSON)

    def test_load_all_data(self, tmp_run_dir):
        """Full load should produce complete SimulationData."""
        self._setup_run_dir(tmp_run_dir)
        loader = DataLoader(str(tmp_run_dir))
        data = loader.load()

        assert isinstance(data, SimulationData)
        assert data.mesh.n_nodes == 4
        assert len(data.modes) == 2
        assert data.summary != {}
        assert data.selected_mode == 0  # default to first mode

    def test_load_with_vtk_field(self, tmp_run_dir):
        """Load with fields.vtk should use VTK data (priority over interpolation)."""
        self._setup_run_dir(tmp_run_dir)
        write_vtk(tmp_run_dir, SAMPLE_VTK_CONTENT)
        loader = DataLoader(str(tmp_run_dir))
        data = loader.load()

        assert data.field is not None
        assert data.field.source == "vtk"

    def test_load_without_vtk_interpolates(self, tmp_run_dir):
        """Without fields.vtk, should interpolate from eigenvectors."""
        self._setup_run_dir(tmp_run_dir)
        loader = DataLoader(str(tmp_run_dir))
        data = loader.load()

        # Eigenvectors are present, so field should be interpolated
        assert data.field is not None
        assert data.field.source == "interpolated"

    def test_load_enriches_q_values(self, tmp_run_dir):
        """Load should enrich modes with Q values from summary."""
        self._setup_run_dir(tmp_run_dir)
        loader = DataLoader(str(tmp_run_dir))
        data = loader.load()

        assert data.modes[0].q_total == 5000.0
        assert data.modes[1].q_total == 3500.0

    def test_load_without_summary(self, tmp_run_dir):
        """Load without post_summary.json should still work."""
        (tmp_run_dir / "mesh.msh").write_text(self.SAMPLE_MSH, encoding="utf-8")
        write_modes(tmp_run_dir, SAMPLE_MODES_JSON)
        loader = DataLoader(str(tmp_run_dir))
        data = loader.load()

        assert data.summary == {}
        assert data.modes[0].q_total is None
