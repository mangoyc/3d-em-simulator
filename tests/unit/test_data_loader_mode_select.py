"""Unit tests for mode selection and field interpolation in data_loader.py."""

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
MeshData = _data_loader.MeshData
ModeInfo = _data_loader.ModeInfo
FieldData = _data_loader.FieldData
VisualizationError = _data_loader.VisualizationError


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_modes(labels: list[str]) -> list[ModeInfo]:
    """Create a list of ModeInfo with given labels, no eigenvectors."""
    return [
        ModeInfo(
            index=i,
            label=lbl,
            frequency_hz=1e9 * (i + 1),
            q_total=1000.0 + i,
            q_conductor=500.0 + i,
            q_dielectric=500.0 + i,
            eigenvector=None,
        )
        for i, lbl in enumerate(labels)
    ]


def make_mesh(n_elements: int) -> MeshData:
    """Create a minimal MeshData with n_elements tetrahedra."""
    # Create n_elements + 1 nodes at least (simplest: n_elements * 4 distinct)
    n_nodes = max(4, n_elements + 3)
    nodes = np.random.rand(n_nodes, 3).astype(np.float64)
    # Simple connectivity: overlapping tets
    tetrahedra = np.zeros((n_elements, 4), dtype=np.int32)
    for i in range(n_elements):
        tetrahedra[i] = [i % n_nodes, (i + 1) % n_nodes, (i + 2) % n_nodes, (i + 3) % n_nodes]
    return MeshData(
        nodes=nodes,
        tetrahedra=tetrahedra,
        n_nodes=n_nodes,
        n_elements=n_elements,
    )


# ---------------------------------------------------------------------------
# Tests: resolve_mode
# ---------------------------------------------------------------------------

class TestResolveMode:
    """Tests for DataLoader.resolve_mode."""

    @pytest.fixture
    def loader(self, tmp_path):
        return DataLoader(str(tmp_path))

    @pytest.fixture
    def modes(self):
        return make_modes(["TE101", "TM010", "TE201"])

    def test_none_selector_returns_first(self, loader, modes):
        """None selector should return index 0 (first mode)."""
        assert loader.resolve_mode(modes, None) == 0

    def test_integer_valid_index(self, loader, modes):
        """Valid integer index should be returned as-is."""
        assert loader.resolve_mode(modes, 0) == 0
        assert loader.resolve_mode(modes, 1) == 1
        assert loader.resolve_mode(modes, 2) == 2

    def test_integer_out_of_range_negative(self, loader, modes):
        """Negative index should raise 'mode index out of range'."""
        with pytest.raises(VisualizationError, match="mode index out of range"):
            loader.resolve_mode(modes, -1)

    def test_integer_out_of_range_too_large(self, loader, modes):
        """Index >= len(modes) should raise 'mode index out of range'."""
        with pytest.raises(VisualizationError, match="mode index out of range"):
            loader.resolve_mode(modes, 3)

        with pytest.raises(VisualizationError, match="mode index out of range"):
            loader.resolve_mode(modes, 100)

    def test_string_label_found(self, loader, modes):
        """String label matching a mode should return that mode's index."""
        assert loader.resolve_mode(modes, "TE101") == 0
        assert loader.resolve_mode(modes, "TM010") == 1
        assert loader.resolve_mode(modes, "TE201") == 2

    def test_string_label_not_found(self, loader, modes):
        """Non-existent label should raise 'mode not found: <label>'."""
        with pytest.raises(VisualizationError, match="mode not found: TE999"):
            loader.resolve_mode(modes, "TE999")

    def test_string_label_case_sensitive(self, loader, modes):
        """Label matching should be case-sensitive."""
        with pytest.raises(VisualizationError, match="mode not found: te101"):
            loader.resolve_mode(modes, "te101")

    def test_empty_modes_integer_raises(self, loader):
        """With empty modes list, any integer index is out of range."""
        with pytest.raises(VisualizationError, match="mode index out of range"):
            loader.resolve_mode([], 0)

    def test_empty_modes_string_raises(self, loader):
        """With empty modes list, any string label is not found."""
        with pytest.raises(VisualizationError, match="mode not found: TE101"):
            loader.resolve_mode([], "TE101")


# ---------------------------------------------------------------------------
# Tests: interpolate_field
# ---------------------------------------------------------------------------

class TestInterpolateField:
    """Tests for DataLoader.interpolate_field."""

    @pytest.fixture
    def loader(self, tmp_path):
        return DataLoader(str(tmp_path))

    def test_exact_eigenvector_length(self, loader):
        """Eigenvector length == n_elements * 3 → direct reshape."""
        n_elements = 5
        mesh = make_mesh(n_elements)
        eigvec = np.arange(n_elements * 3, dtype=np.float64)
        mode = ModeInfo(
            index=0, label="TE101", frequency_hz=1e9,
            q_total=None, q_conductor=None, q_dielectric=None,
            eigenvector=eigvec,
        )

        result = loader.interpolate_field(mesh, mode)

        assert isinstance(result, FieldData)
        assert result.vectors.shape == (n_elements, 3)
        assert result.magnitude.shape == (n_elements,)
        assert result.source == "interpolated"
        np.testing.assert_array_equal(result.vectors, eigvec.reshape(n_elements, 3))

    def test_eigenvector_longer_than_needed(self, loader):
        """Extra DOFs are truncated."""
        n_elements = 3
        mesh = make_mesh(n_elements)
        # Provide more values than needed
        eigvec = np.arange(n_elements * 3 + 10, dtype=np.float64)
        mode = ModeInfo(
            index=0, label="TE101", frequency_hz=1e9,
            q_total=None, q_conductor=None, q_dielectric=None,
            eigenvector=eigvec,
        )

        result = loader.interpolate_field(mesh, mode)

        assert result.vectors.shape == (n_elements, 3)
        # Should use only the first n_elements*3 values
        expected = eigvec[: n_elements * 3].reshape(n_elements, 3)
        np.testing.assert_array_equal(result.vectors, expected)

    def test_eigenvector_shorter_than_needed(self, loader):
        """Shorter eigenvector is zero-padded."""
        n_elements = 4
        mesh = make_mesh(n_elements)
        # Provide fewer values than needed
        short_vec = np.array([1.0, 2.0, 3.0, 4.0, 5.0], dtype=np.float64)
        mode = ModeInfo(
            index=0, label="TE101", frequency_hz=1e9,
            q_total=None, q_conductor=None, q_dielectric=None,
            eigenvector=short_vec,
        )

        result = loader.interpolate_field(mesh, mode)

        assert result.vectors.shape == (n_elements, 3)
        # First 5 values from short_vec, rest zero-padded
        expected_flat = np.zeros(n_elements * 3, dtype=np.float64)
        expected_flat[:5] = short_vec
        expected = expected_flat.reshape(n_elements, 3)
        np.testing.assert_array_equal(result.vectors, expected)

    def test_magnitude_computed_correctly(self, loader):
        """Magnitude should be L2 norm of each row."""
        n_elements = 2
        mesh = make_mesh(n_elements)
        eigvec = np.array([3.0, 4.0, 0.0, 0.0, 0.0, 5.0], dtype=np.float64)
        mode = ModeInfo(
            index=0, label="TE101", frequency_hz=1e9,
            q_total=None, q_conductor=None, q_dielectric=None,
            eigenvector=eigvec,
        )

        result = loader.interpolate_field(mesh, mode)

        expected_mag = np.array([5.0, 5.0])
        np.testing.assert_allclose(result.magnitude, expected_mag)

    def test_single_element(self, loader):
        """Works with a single tetrahedron."""
        mesh = make_mesh(1)
        eigvec = np.array([1.0, 0.0, 0.0], dtype=np.float64)
        mode = ModeInfo(
            index=0, label="TE101", frequency_hz=1e9,
            q_total=None, q_conductor=None, q_dielectric=None,
            eigenvector=eigvec,
        )

        result = loader.interpolate_field(mesh, mode)

        assert result.vectors.shape == (1, 3)
        np.testing.assert_array_equal(result.vectors[0], [1.0, 0.0, 0.0])
        np.testing.assert_allclose(result.magnitude[0], 1.0)


# ---------------------------------------------------------------------------
# Tests: load() integration with mode selection and interpolation
# ---------------------------------------------------------------------------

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
2 4 0 1 2 4 3
$EndElements
"""


class TestLoadIntegration:
    """Integration tests for load() with mode selection and field interpolation."""

    @pytest.fixture
    def run_dir(self, tmp_path):
        """Set up a run directory with mesh and modes files."""
        # Write mesh
        (tmp_path / "mesh.msh").write_text(SAMPLE_MSH, encoding="utf-8")
        # Write modes.json with eigenvectors
        modes_data = {
            "modes": [
                {
                    "label": "TE101",
                    "frequency_hz": 2.4e9,
                    "q_total": 5000.0,
                    "q_conductor": 3000.0,
                    "q_dielectric": 2000.0,
                    "eigenvector": [1.0, 0.0, 0.0, 0.0, 1.0, 0.0],
                },
                {
                    "label": "TM010",
                    "frequency_hz": 3.1e9,
                    "q_total": 4000.0,
                    "q_conductor": 2500.0,
                    "q_dielectric": 1500.0,
                    "eigenvector": [0.0, 0.0, 1.0, 0.0, 0.0, 1.0],
                },
            ]
        }
        (tmp_path / "modes.json").write_text(
            json.dumps(modes_data), encoding="utf-8"
        )
        return tmp_path

    def test_load_default_selects_first_mode(self, run_dir):
        """Default (None) mode_selector selects mode 0."""
        loader = DataLoader(str(run_dir))
        data = loader.load()
        assert data.selected_mode == 0

    def test_load_by_label(self, run_dir):
        """Selecting by label 'TM010' selects mode index 1."""
        loader = DataLoader(str(run_dir))
        data = loader.load(mode_selector="TM010")
        assert data.selected_mode == 1

    def test_load_by_index(self, run_dir):
        """Selecting by integer index works."""
        loader = DataLoader(str(run_dir))
        data = loader.load(mode_selector=1)
        assert data.selected_mode == 1

    def test_load_interpolates_field_when_no_vtk(self, run_dir):
        """When no fields.vtk, field is interpolated from eigenvector."""
        loader = DataLoader(str(run_dir))
        data = loader.load(mode_selector="TE101")

        assert data.field is not None
        assert data.field.source == "interpolated"
        # 2 elements in mesh, eigvec = [1,0,0, 0,1,0]
        assert data.field.vectors.shape == (2, 3)
        np.testing.assert_array_equal(data.field.vectors[0], [1.0, 0.0, 0.0])
        np.testing.assert_array_equal(data.field.vectors[1], [0.0, 1.0, 0.0])

    def test_load_invalid_label_raises(self, run_dir):
        """Invalid mode label raises VisualizationError."""
        loader = DataLoader(str(run_dir))
        with pytest.raises(VisualizationError, match="mode not found: INVALID"):
            loader.load(mode_selector="INVALID")

    def test_load_invalid_index_raises(self, run_dir):
        """Out-of-range mode index raises VisualizationError."""
        loader = DataLoader(str(run_dir))
        with pytest.raises(VisualizationError, match="mode index out of range"):
            loader.load(mode_selector=5)
