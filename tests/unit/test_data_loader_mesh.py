"""Unit tests for the MSH 2.2 mesh parser in data_loader.py."""

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

# Import data_loader from the hyphenated skill directory via importlib
_SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "skills" / "interactive-visualization" / "scripts"
_spec = importlib.util.spec_from_file_location("data_loader", _SCRIPTS_DIR / "data_loader.py")
_data_loader = importlib.util.module_from_spec(_spec)
sys.modules["data_loader"] = _data_loader
_spec.loader.exec_module(_data_loader)

DataLoader = _data_loader.DataLoader
MeshData = _data_loader.MeshData
VisualizationError = _data_loader.VisualizationError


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
1
1 4 0 1 2 3 4
$EndElements
"""

SAMPLE_MSH_WITH_TAGS = """\
$MeshFormat
2.2 0 8
$EndMeshFormat
$Nodes
5
1 0.0 0.0 0.0
2 1.0 0.0 0.0
3 0.0 1.0 0.0
4 0.0 0.0 1.0
5 1.0 1.0 1.0
$EndNodes
$Elements
3
1 4 2 1 5 1 2 3 4
2 4 2 1 5 2 3 4 5
3 2 2 1 5 1 2 3
$EndElements
"""


@pytest.fixture
def tmp_run_dir(tmp_path):
    """Create a temporary run directory."""
    return tmp_path


def write_msh(run_dir: Path, content: str):
    """Write mesh.msh to the run directory."""
    (run_dir / "mesh.msh").write_text(content, encoding="utf-8")


class TestLoadMeshBasic:
    """Basic mesh loading tests."""

    def test_parse_single_tetrahedron(self, tmp_run_dir):
        """Single tet with 4 nodes, zero tags."""
        write_msh(tmp_run_dir, SAMPLE_MSH)
        loader = DataLoader(str(tmp_run_dir))
        mesh = loader._load_mesh()

        assert isinstance(mesh, MeshData)
        assert mesh.n_nodes == 4
        assert mesh.n_elements == 1
        assert mesh.nodes.shape == (4, 3)
        assert mesh.tetrahedra.shape == (1, 4)
        assert mesh.nodes.dtype == np.float64
        assert mesh.tetrahedra.dtype == np.int32

    def test_node_coordinates_correct(self, tmp_run_dir):
        """Verify node coordinates are parsed correctly."""
        write_msh(tmp_run_dir, SAMPLE_MSH)
        loader = DataLoader(str(tmp_run_dir))
        mesh = loader._load_mesh()

        expected_nodes = np.array(
            [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
            dtype=np.float64,
        )
        np.testing.assert_array_equal(mesh.nodes, expected_nodes)

    def test_tetrahedra_zero_based(self, tmp_run_dir):
        """Connectivity should be converted from 1-based to 0-based."""
        write_msh(tmp_run_dir, SAMPLE_MSH)
        loader = DataLoader(str(tmp_run_dir))
        mesh = loader._load_mesh()

        # MSH has nodes 1,2,3,4 -> 0-based: 0,1,2,3
        np.testing.assert_array_equal(mesh.tetrahedra[0], [0, 1, 2, 3])

    def test_multiple_tets_with_tags(self, tmp_run_dir):
        """Multiple tets with tags, plus non-tet elements filtered out."""
        write_msh(tmp_run_dir, SAMPLE_MSH_WITH_TAGS)
        loader = DataLoader(str(tmp_run_dir))
        mesh = loader._load_mesh()

        # Only type-4 elements are kept (2 tets)
        assert mesh.n_nodes == 5
        assert mesh.n_elements == 2
        assert mesh.tetrahedra.shape == (2, 4)
        # First tet: nodes 1,2,3,4 -> 0-based 0,1,2,3
        np.testing.assert_array_equal(mesh.tetrahedra[0], [0, 1, 2, 3])
        # Second tet: nodes 2,3,4,5 -> 0-based 1,2,3,4
        np.testing.assert_array_equal(mesh.tetrahedra[1], [1, 2, 3, 4])


class TestLoadMeshErrors:
    """Error handling tests."""

    def test_missing_mesh_file(self, tmp_run_dir):
        """Should raise VisualizationError when mesh.msh doesn't exist."""
        loader = DataLoader(str(tmp_run_dir))
        with pytest.raises(VisualizationError, match="mesh.msh not found or invalid"):
            loader._load_mesh()

    def test_empty_file(self, tmp_run_dir):
        """Empty mesh file should raise error."""
        write_msh(tmp_run_dir, "")
        loader = DataLoader(str(tmp_run_dir))
        with pytest.raises(VisualizationError, match="mesh.msh not found or invalid"):
            loader._load_mesh()

    def test_no_nodes_section(self, tmp_run_dir):
        """Missing $Nodes section."""
        content = """\
$MeshFormat
2.2 0 8
$EndMeshFormat
$Elements
1
1 4 0 1 2 3 4
$EndElements
"""
        write_msh(tmp_run_dir, content)
        loader = DataLoader(str(tmp_run_dir))
        with pytest.raises(VisualizationError, match="mesh.msh not found or invalid"):
            loader._load_mesh()

    def test_no_elements_section(self, tmp_run_dir):
        """Missing $Elements section."""
        content = """\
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
"""
        write_msh(tmp_run_dir, content)
        loader = DataLoader(str(tmp_run_dir))
        with pytest.raises(VisualizationError, match="mesh.msh not found or invalid"):
            loader._load_mesh()

    def test_no_tetrahedra_in_elements(self, tmp_run_dir):
        """Elements section with no type-4 elements should raise error."""
        content = """\
$MeshFormat
2.2 0 8
$EndMeshFormat
$Nodes
3
1 0.0 0.0 0.0
2 1.0 0.0 0.0
3 0.0 1.0 0.0
$EndNodes
$Elements
1
1 2 0 1 2 3
$EndElements
"""
        write_msh(tmp_run_dir, content)
        loader = DataLoader(str(tmp_run_dir))
        with pytest.raises(VisualizationError, match="mesh.msh not found or invalid"):
            loader._load_mesh()

    def test_invalid_node_index_out_of_range(self, tmp_run_dir):
        """Tet referencing a node index beyond n_nodes should raise error."""
        content = """\
$MeshFormat
2.2 0 8
$EndMeshFormat
$Nodes
3
1 0.0 0.0 0.0
2 1.0 0.0 0.0
3 0.0 1.0 0.0
$EndNodes
$Elements
1
1 4 0 1 2 3 5
$EndElements
"""
        write_msh(tmp_run_dir, content)
        loader = DataLoader(str(tmp_run_dir))
        with pytest.raises(VisualizationError, match="mesh.msh not found or invalid"):
            loader._load_mesh()

    def test_truncated_node_line(self, tmp_run_dir):
        """Node line with insufficient coordinates."""
        content = """\
$MeshFormat
2.2 0 8
$EndMeshFormat
$Nodes
4
1 0.0 0.0
2 1.0 0.0 0.0
3 0.0 1.0 0.0
4 0.0 0.0 1.0
$EndNodes
$Elements
1
1 4 0 1 2 3 4
$EndElements
"""
        write_msh(tmp_run_dir, content)
        loader = DataLoader(str(tmp_run_dir))
        with pytest.raises(VisualizationError, match="mesh.msh not found or invalid"):
            loader._load_mesh()
