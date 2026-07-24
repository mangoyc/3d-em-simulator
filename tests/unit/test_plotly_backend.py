"""Unit tests for the PlotlyBackend module.

Tests surface extraction, centroid computation, and HTML rendering
for the Plotly lightweight visualization backend.
"""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

import numpy as np
import pytest

# ---------------------------------------------------------------------------
# Import plotly_backend and dependencies via importlib (hyphenated directory)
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

# Load backend_router (dependency of plotly_backend)
_br_spec = importlib.util.spec_from_file_location(
    "backend_router", _SCRIPTS_DIR / "backend_router.py"
)
_backend_router = importlib.util.module_from_spec(_br_spec)
sys.modules["backend_router"] = _backend_router
_br_spec.loader.exec_module(_backend_router)

Result = _backend_router.Result

# Load plotly_backend
_pb_spec = importlib.util.spec_from_file_location(
    "plotly_backend", _SCRIPTS_DIR / "plotly_backend.py"
)
_plotly_backend = importlib.util.module_from_spec(_pb_spec)
sys.modules["plotly_backend"] = _plotly_backend
_pb_spec.loader.exec_module(_plotly_backend)

PlotlyBackend = _plotly_backend.PlotlyBackend


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def single_tet_mesh() -> MeshData:
    """A minimal mesh with a single tetrahedron (4 nodes, 1 element)."""
    nodes = np.array(
        [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
        dtype=np.float64,
    )
    tetrahedra = np.array([[0, 1, 2, 3]], dtype=np.int32)
    return MeshData(nodes=nodes, tetrahedra=tetrahedra, n_nodes=4, n_elements=1)


@pytest.fixture
def two_tet_mesh() -> MeshData:
    """A mesh with 2 tetrahedra sharing one face (5 nodes, 2 elements).

    Tet 1: (0, 1, 2, 3) — shares face (0,1,2) with Tet 2
    Tet 2: (0, 1, 2, 4)
    """
    nodes = np.array(
        [
            [0.0, 0.0, 0.0],
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
            [0.0, 0.0, 1.0],
            [0.0, 0.0, -1.0],
        ],
        dtype=np.float64,
    )
    tetrahedra = np.array([[0, 1, 2, 3], [0, 1, 2, 4]], dtype=np.int32)
    return MeshData(nodes=nodes, tetrahedra=tetrahedra, n_nodes=5, n_elements=2)


@pytest.fixture
def sample_simulation_data(single_tet_mesh) -> SimulationData:
    """Full SimulationData with a single tetrahedron and field data."""
    modes = [
        ModeInfo(
            index=0,
            label="TE101",
            frequency_hz=2.45e9,
            q_total=5000.0,
            q_conductor=6000.0,
            q_dielectric=30000.0,
            eigenvector=np.array([1.0, 0.0, 0.5]),
        )
    ]
    field = FieldData(
        vectors=np.array([[1.0, 0.0, 0.5]], dtype=np.float64),
        magnitude=np.array([np.sqrt(1.0 + 0.25)], dtype=np.float64),
        source="interpolated",
    )
    return SimulationData(
        mesh=single_tet_mesh,
        modes=modes,
        summary={},
        field=field,
        selected_mode=0,
    )


# ---------------------------------------------------------------------------
# Surface extraction tests
# ---------------------------------------------------------------------------


class TestExtractSurface:
    """Tests for PlotlyBackend._extract_surface."""

    def test_single_tet_has_4_boundary_faces(self, single_tet_mesh, tmp_path):
        """A single tetrahedron has 4 faces, all boundary (no shared faces)."""
        backend = PlotlyBackend(str(tmp_path))
        i_arr, j_arr, k_arr = backend._extract_surface(single_tet_mesh)

        # Single tetrahedron: 4 triangular faces, all boundary
        assert len(i_arr) == 4
        assert len(j_arr) == 4
        assert len(k_arr) == 4

    def test_two_tets_shared_face_removed(self, two_tet_mesh, tmp_path):
        """Two tetrahedra sharing one face: shared face is removed from boundary.

        Tet1 has 4 faces, Tet2 has 4 faces = 8 total.
        1 shared face is removed from both → 8 - 2 = 6 boundary faces.
        """
        backend = PlotlyBackend(str(tmp_path))
        i_arr, j_arr, k_arr = backend._extract_surface(two_tet_mesh)

        assert len(i_arr) == 6
        assert len(j_arr) == 6
        assert len(k_arr) == 6

    def test_surface_indices_in_valid_range(self, two_tet_mesh, tmp_path):
        """All returned triangle vertex indices are within [0, n_nodes-1]."""
        backend = PlotlyBackend(str(tmp_path))
        i_arr, j_arr, k_arr = backend._extract_surface(two_tet_mesh)

        all_indices = np.concatenate([i_arr, j_arr, k_arr])
        assert np.all(all_indices >= 0)
        assert np.all(all_indices < two_tet_mesh.n_nodes)

    def test_surface_faces_unique(self, single_tet_mesh, tmp_path):
        """Each boundary face appears exactly once (no duplicates)."""
        backend = PlotlyBackend(str(tmp_path))
        i_arr, j_arr, k_arr = backend._extract_surface(single_tet_mesh)

        faces_set = set()
        for idx in range(len(i_arr)):
            face = tuple(sorted([int(i_arr[idx]), int(j_arr[idx]), int(k_arr[idx])]))
            faces_set.add(face)

        # No duplicates: set size == array length
        assert len(faces_set) == len(i_arr)


# ---------------------------------------------------------------------------
# Centroid computation tests
# ---------------------------------------------------------------------------


class TestComputeCentroids:
    """Tests for PlotlyBackend._compute_centroids."""

    def test_single_tet_centroid(self, single_tet_mesh, tmp_path):
        """Centroid of a regular tet with vertices at origin + unit axes."""
        backend = PlotlyBackend(str(tmp_path))
        centroids = backend._compute_centroids(single_tet_mesh)

        assert centroids.shape == (1, 3)
        expected = np.array([[0.25, 0.25, 0.25]])
        np.testing.assert_allclose(centroids, expected)

    def test_two_tets_centroids_shape(self, two_tet_mesh, tmp_path):
        """Two tetrahedra produce 2 centroids."""
        backend = PlotlyBackend(str(tmp_path))
        centroids = backend._compute_centroids(two_tet_mesh)

        assert centroids.shape == (2, 3)

    def test_centroid_is_average_of_vertices(self, tmp_path):
        """Centroid equals mean of the 4 vertex coordinates."""
        nodes = np.array(
            [[1.0, 2.0, 3.0], [4.0, 5.0, 6.0], [7.0, 8.0, 9.0], [10.0, 11.0, 12.0]],
            dtype=np.float64,
        )
        tets = np.array([[0, 1, 2, 3]], dtype=np.int32)
        mesh = MeshData(nodes=nodes, tetrahedra=tets, n_nodes=4, n_elements=1)

        backend = PlotlyBackend(str(tmp_path))
        centroids = backend._compute_centroids(mesh)

        expected = nodes.mean(axis=0, keepdims=True)
        np.testing.assert_allclose(centroids, expected)


# ---------------------------------------------------------------------------
# Render (HTML generation) tests
# ---------------------------------------------------------------------------


class TestRender:
    """Tests for PlotlyBackend.render — HTML generation end-to-end."""

    def test_render_produces_html_file(self, sample_simulation_data, tmp_path):
        """render() creates visualization.html in run_dir."""
        backend = PlotlyBackend(str(tmp_path))
        result = backend.render({}, sample_simulation_data)

        assert result.ok is True
        assert "visualization.html" in result.artifacts

        html_path = tmp_path / "visualization.html"
        assert html_path.exists()

    def test_html_contains_plotly_cdn(self, sample_simulation_data, tmp_path):
        """Generated HTML includes plotly.js CDN reference."""
        backend = PlotlyBackend(str(tmp_path))
        backend.render({}, sample_simulation_data)

        html_path = tmp_path / "visualization.html"
        content = html_path.read_text(encoding="utf-8")
        assert "plotly" in content.lower()
        assert "cdn" in content.lower() or "plotly.min.js" in content.lower() or "https://" in content

    def test_html_is_valid_html_structure(self, sample_simulation_data, tmp_path):
        """Generated HTML has basic structure (html, head, body tags)."""
        backend = PlotlyBackend(str(tmp_path))
        backend.render({}, sample_simulation_data)

        html_path = tmp_path / "visualization.html"
        content = html_path.read_text(encoding="utf-8")
        assert "<html" in content.lower()
        assert "</html>" in content.lower()

    def test_render_without_field_data(self, single_tet_mesh, tmp_path):
        """render() succeeds even without field data (mesh-only display)."""
        data = SimulationData(
            mesh=single_tet_mesh,
            modes=[],
            summary={},
            field=None,
            selected_mode=None,
        )
        backend = PlotlyBackend(str(tmp_path))
        result = backend.render({}, data)

        assert result.ok is True
        assert (tmp_path / "visualization.html").exists()

    def test_render_with_mode_label_in_title(self, sample_simulation_data, tmp_path):
        """HTML title includes the mode label and frequency."""
        backend = PlotlyBackend(str(tmp_path))
        backend.render({}, sample_simulation_data)

        html_path = tmp_path / "visualization.html"
        content = html_path.read_text(encoding="utf-8")
        assert "TE101" in content
        assert "2.45" in content  # frequency in GHz

    def test_render_result_has_correct_artifact_name(
        self, sample_simulation_data, tmp_path
    ):
        """Result artifact list contains exactly 'visualization.html'."""
        backend = PlotlyBackend(str(tmp_path))
        result = backend.render({}, sample_simulation_data)

        assert result.artifacts == ["visualization.html"]
        assert result.error is None


# ---------------------------------------------------------------------------
# Multi-mode switching and info panel tests (Task 4.2)
# ---------------------------------------------------------------------------


class TestMultiModeDropdown:
    """Tests for multi-mode dropdown menu and info panel (Req 3.3, 3.4, 3.5)."""

    @pytest.fixture
    def multi_mode_data(self, single_tet_mesh) -> SimulationData:
        """SimulationData with 3 modes for testing multi-mode switching."""
        modes = [
            ModeInfo(
                index=0,
                label="TE101",
                frequency_hz=2.45e9,
                q_total=5000.0,
                q_conductor=6000.0,
                q_dielectric=30000.0,
                eigenvector=np.array([1.0, 0.0, 0.5]),
            ),
            ModeInfo(
                index=1,
                label="TM010",
                frequency_hz=3.12e9,
                q_total=4200.0,
                q_conductor=5100.0,
                q_dielectric=25000.0,
                eigenvector=np.array([0.0, 1.0, 0.3]),
            ),
            ModeInfo(
                index=2,
                label="TE201",
                frequency_hz=4.78e9,
                q_total=3800.0,
                q_conductor=4500.0,
                q_dielectric=20000.0,
                eigenvector=np.array([0.5, 0.5, 1.0]),
            ),
        ]
        field = FieldData(
            vectors=np.array([[1.0, 0.0, 0.5]], dtype=np.float64),
            magnitude=np.array([np.sqrt(1.25)], dtype=np.float64),
            source="interpolated",
        )
        return SimulationData(
            mesh=single_tet_mesh,
            modes=modes,
            summary={},
            field=field,
            selected_mode=0,
        )

    def test_multi_mode_generates_html(self, multi_mode_data, tmp_path):
        """Multi-mode render produces visualization.html successfully."""
        backend = PlotlyBackend(str(tmp_path))
        result = backend.render({}, multi_mode_data)

        assert result.ok is True
        assert "visualization.html" in result.artifacts
        assert (tmp_path / "visualization.html").exists()

    def test_multi_mode_html_contains_dropdown(self, multi_mode_data, tmp_path):
        """HTML includes updatemenus (dropdown) for mode switching."""
        backend = PlotlyBackend(str(tmp_path))
        backend.render({}, multi_mode_data)

        content = (tmp_path / "visualization.html").read_text(encoding="utf-8")
        # Plotly encodes updatemenus in the JSON config
        assert "updatemenus" in content

    def test_multi_mode_html_contains_all_mode_labels(self, multi_mode_data, tmp_path):
        """HTML includes all mode labels in the dropdown options."""
        backend = PlotlyBackend(str(tmp_path))
        backend.render({}, multi_mode_data)

        content = (tmp_path / "visualization.html").read_text(encoding="utf-8")
        assert "TE101" in content
        assert "TM010" in content
        assert "TE201" in content

    def test_multi_mode_dropdown_shows_freq_and_q(self, multi_mode_data, tmp_path):
        """Dropdown labels include frequency (GHz) and Q factor."""
        backend = PlotlyBackend(str(tmp_path))
        backend.render({}, multi_mode_data)

        content = (tmp_path / "visualization.html").read_text(encoding="utf-8")
        # Check that frequency values appear (in GHz)
        assert "2.45" in content   # TE101 freq
        assert "3.12" in content   # TM010 freq
        assert "4.78" in content   # TE201 freq
        # Q factor values
        assert "5000" in content   # TE101 Q_total
        assert "4200" in content   # TM010 Q_total

    def test_multi_mode_info_panel_present(self, multi_mode_data, tmp_path):
        """HTML includes mode info annotation with Q factor details."""
        backend = PlotlyBackend(str(tmp_path))
        backend.render({}, multi_mode_data)

        content = (tmp_path / "visualization.html").read_text(encoding="utf-8")
        # Info panel shows Q_conductor and Q_dielectric
        assert "Q_total" in content
        assert "Q_conductor" in content
        assert "Q_dielectric" in content

    def test_multi_mode_surface_always_visible(self, multi_mode_data, tmp_path):
        """The Mesh3d surface trace should always be visible (trace 0)."""
        backend = PlotlyBackend(str(tmp_path))
        backend.render({}, multi_mode_data)

        content = (tmp_path / "visualization.html").read_text(encoding="utf-8")
        # The Cavity Surface trace name should be present
        assert "Cavity Surface" in content

    def test_multi_mode_html_contains_cdn_plotly(self, multi_mode_data, tmp_path):
        """Self-contained HTML uses CDN plotly.js."""
        backend = PlotlyBackend(str(tmp_path))
        backend.render({}, multi_mode_data)

        content = (tmp_path / "visualization.html").read_text(encoding="utf-8")
        assert "cdn.plot.ly" in content or "plotly" in content.lower()
        assert "<html" in content.lower()

    def test_multi_mode_atomic_write(self, multi_mode_data, tmp_path):
        """HTML is written atomically (file exists and is non-empty)."""
        backend = PlotlyBackend(str(tmp_path))
        result = backend.render({}, multi_mode_data)

        assert result.ok is True
        html_path = tmp_path / "visualization.html"
        assert html_path.exists()
        assert html_path.stat().st_size > 0

    def test_two_modes_triggers_multimode(self, single_tet_mesh, tmp_path):
        """Even with just 2 modes, multi-mode dropdown is generated."""
        modes = [
            ModeInfo(
                index=0, label="TE101", frequency_hz=2.0e9,
                q_total=1000.0, q_conductor=1200.0, q_dielectric=10000.0,
                eigenvector=np.array([1.0, 0.0, 0.0]),
            ),
            ModeInfo(
                index=1, label="TM010", frequency_hz=3.0e9,
                q_total=2000.0, q_conductor=2500.0, q_dielectric=15000.0,
                eigenvector=np.array([0.0, 1.0, 0.0]),
            ),
        ]
        data = SimulationData(
            mesh=single_tet_mesh, modes=modes, summary={},
            field=None, selected_mode=0,
        )
        backend = PlotlyBackend(str(tmp_path))
        result = backend.render({}, data)

        assert result.ok is True
        content = (tmp_path / "visualization.html").read_text(encoding="utf-8")
        assert "updatemenus" in content
        assert "TE101" in content
        assert "TM010" in content


class TestComputeAllModeFields:
    """Tests for PlotlyBackend._compute_all_mode_fields helper."""

    def test_returns_field_for_each_mode_with_eigenvector(self, single_tet_mesh, tmp_path):
        """All modes with eigenvectors get field data computed."""
        modes = [
            ModeInfo(
                index=0, label="TE101", frequency_hz=2.0e9,
                q_total=1000.0, q_conductor=None, q_dielectric=None,
                eigenvector=np.array([1.0, 0.0, 0.5]),
            ),
            ModeInfo(
                index=1, label="TM010", frequency_hz=3.0e9,
                q_total=2000.0, q_conductor=None, q_dielectric=None,
                eigenvector=np.array([0.0, 1.0, 0.3]),
            ),
        ]
        data = SimulationData(
            mesh=single_tet_mesh, modes=modes, summary={},
            field=None, selected_mode=0,
        )

        backend = PlotlyBackend(str(tmp_path))
        fields = backend._compute_all_mode_fields(data)

        assert 0 in fields
        assert 1 in fields
        assert fields[0] is not None
        assert fields[1] is not None
        assert fields[0].vectors.shape == (1, 3)
        assert fields[1].vectors.shape == (1, 3)

    def test_mode_without_eigenvector_returns_none(self, single_tet_mesh, tmp_path):
        """Modes without eigenvectors map to None."""
        modes = [
            ModeInfo(
                index=0, label="TE101", frequency_hz=2.0e9,
                q_total=1000.0, q_conductor=None, q_dielectric=None,
                eigenvector=np.array([1.0, 0.0, 0.5]),
            ),
            ModeInfo(
                index=1, label="TM010", frequency_hz=3.0e9,
                q_total=2000.0, q_conductor=None, q_dielectric=None,
                eigenvector=None,  # No eigenvector
            ),
        ]
        data = SimulationData(
            mesh=single_tet_mesh, modes=modes, summary={},
            field=None, selected_mode=0,
        )

        backend = PlotlyBackend(str(tmp_path))
        fields = backend._compute_all_mode_fields(data)

        assert fields[0] is not None
        assert fields[1] is None

    def test_selected_mode_uses_preloaded_field(self, single_tet_mesh, tmp_path):
        """When data.field is set, the selected mode uses that pre-loaded field."""
        preloaded_field = FieldData(
            vectors=np.array([[9.0, 8.0, 7.0]], dtype=np.float64),
            magnitude=np.array([99.0], dtype=np.float64),
            source="vtk",
        )
        modes = [
            ModeInfo(
                index=0, label="TE101", frequency_hz=2.0e9,
                q_total=1000.0, q_conductor=None, q_dielectric=None,
                eigenvector=np.array([1.0, 0.0, 0.5]),
            ),
            ModeInfo(
                index=1, label="TM010", frequency_hz=3.0e9,
                q_total=2000.0, q_conductor=None, q_dielectric=None,
                eigenvector=np.array([0.0, 1.0, 0.3]),
            ),
        ]
        data = SimulationData(
            mesh=single_tet_mesh, modes=modes, summary={},
            field=preloaded_field, selected_mode=0,
        )

        backend = PlotlyBackend(str(tmp_path))
        fields = backend._compute_all_mode_fields(data)

        # Selected mode (0) should use the pre-loaded vtk field
        assert fields[0] is preloaded_field
        assert fields[0].source == "vtk"
        # Other mode uses interpolation
        assert fields[1] is not None
        assert fields[1].source == "interpolated"


class TestBuildModeInfoText:
    """Tests for PlotlyBackend._build_mode_info_text."""

    def test_includes_label_and_frequency(self, tmp_path):
        """Info text contains mode label and frequency in GHz."""
        mode = ModeInfo(
            index=0, label="TE101", frequency_hz=2.45e9,
            q_total=5000.0, q_conductor=6000.0, q_dielectric=30000.0,
            eigenvector=None,
        )
        backend = PlotlyBackend(str(tmp_path))
        text = backend._build_mode_info_text(mode)

        assert "TE101" in text
        assert "2.45" in text

    def test_includes_all_q_factors(self, tmp_path):
        """Info text includes Q_total, Q_conductor, Q_dielectric when available."""
        mode = ModeInfo(
            index=0, label="TM010", frequency_hz=3.0e9,
            q_total=4200.0, q_conductor=5100.0, q_dielectric=25000.0,
            eigenvector=None,
        )
        backend = PlotlyBackend(str(tmp_path))
        text = backend._build_mode_info_text(mode)

        assert "Q_total" in text
        assert "4200" in text
        assert "Q_conductor" in text
        assert "5100" in text
        assert "Q_dielectric" in text
        assert "25000" in text

    def test_omits_none_q_values(self, tmp_path):
        """Info text omits Q values that are None."""
        mode = ModeInfo(
            index=0, label="TE101", frequency_hz=2.0e9,
            q_total=None, q_conductor=None, q_dielectric=None,
            eigenvector=None,
        )
        backend = PlotlyBackend(str(tmp_path))
        text = backend._build_mode_info_text(mode)

        assert "TE101" in text
        assert "Q_total" not in text
        assert "Q_conductor" not in text
        assert "Q_dielectric" not in text


class TestModeInfoAnnotation:
    """Tests for PlotlyBackend._mode_info_annotation."""

    def test_annotation_structure(self, tmp_path):
        """Annotation has expected keys for Plotly layout."""
        backend = PlotlyBackend(str(tmp_path))
        annotation = backend._mode_info_annotation("test text")

        assert annotation["text"] == "test text"
        assert annotation["showarrow"] is False
        assert annotation["xref"] == "paper"
        assert annotation["yref"] == "paper"
        assert "bordercolor" in annotation
        assert "bgcolor" in annotation

    def test_annotation_positioned_top_right(self, tmp_path):
        """Annotation is anchored to top-right corner."""
        backend = PlotlyBackend(str(tmp_path))
        annotation = backend._mode_info_annotation("info")

        assert annotation["x"] == 1.0
        assert annotation["y"] == 1.0
        assert annotation["xanchor"] == "right"
        assert annotation["yanchor"] == "top"
