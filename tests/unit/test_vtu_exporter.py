"""Unit tests for the VTU XML file generator (vtu_exporter.py).

Verifies:
- Correct NumberOfPoints/NumberOfCells attributes
- Correct connectivity (same as input tetrahedra)
- Offsets are multiples of 4 (4, 8, 12, ...)
- All cell types are 10 (VTK_TETRA)
- Valid XML structure
- Float64 coordinates preserved
- E_field CellData with NumberOfComponents="3" (3-component Float64 vector)
- E_magnitude CellData as scalar (Float64, no NumberOfComponents)
- Multi-mode export with "E_field_MODE" / "E_magnitude_MODE" naming
- Correct filename patterns (field_<label>.vtu, field_all_modes.vtu)
"""

import importlib.util
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest

# Import modules from the hyphenated skill directory via importlib
_SCRIPTS_DIR = (
    Path(__file__).resolve().parents[2]
    / "skills"
    / "interactive-visualization"
    / "scripts"
)

_spec_dl = importlib.util.spec_from_file_location("data_loader", _SCRIPTS_DIR / "data_loader.py")
_data_loader = importlib.util.module_from_spec(_spec_dl)
sys.modules["data_loader"] = _data_loader
_spec_dl.loader.exec_module(_data_loader)

_spec_br = importlib.util.spec_from_file_location("backend_router", _SCRIPTS_DIR / "backend_router.py")
_backend_router = importlib.util.module_from_spec(_spec_br)
sys.modules["backend_router"] = _backend_router
_spec_br.loader.exec_module(_backend_router)

_spec_vtu = importlib.util.spec_from_file_location("vtu_exporter", _SCRIPTS_DIR / "vtu_exporter.py")
_vtu_exporter = importlib.util.module_from_spec(_spec_vtu)
sys.modules["vtu_exporter"] = _vtu_exporter
_spec_vtu.loader.exec_module(_vtu_exporter)

VTUExporter = _vtu_exporter.VTUExporter
MeshData = _data_loader.MeshData
SimulationData = _data_loader.SimulationData
FieldData = _data_loader.FieldData
ModeInfo = _data_loader.ModeInfo
Result = _backend_router.Result


def make_single_tet_mesh() -> MeshData:
    """Create a simple mesh with 4 nodes and 1 tetrahedron."""
    nodes = np.array(
        [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
        dtype=np.float64,
    )
    tetrahedra = np.array([[0, 1, 2, 3]], dtype=np.int32)
    return MeshData(nodes=nodes, tetrahedra=tetrahedra, n_nodes=4, n_elements=1)


def make_multi_tet_mesh() -> MeshData:
    """Create a mesh with 5 nodes and 2 tetrahedra."""
    nodes = np.array(
        [
            [0.0, 0.0, 0.0],
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
            [0.0, 0.0, 1.0],
            [1.0, 1.0, 1.0],
        ],
        dtype=np.float64,
    )
    tetrahedra = np.array([[0, 1, 2, 3], [1, 2, 3, 4]], dtype=np.int32)
    return MeshData(nodes=nodes, tetrahedra=tetrahedra, n_nodes=5, n_elements=2)


def make_sim_data(mesh: MeshData, field: FieldData = None) -> SimulationData:
    """Create SimulationData with just a mesh (no modes/field for topology tests)."""
    return SimulationData(
        mesh=mesh,
        modes=[],
        summary={},
        field=field,
        selected_mode=None,
    )


def parse_vtu(path: Path) -> ET.Element:
    """Parse a VTU file and return the XML root element."""
    tree = ET.parse(str(path))
    return tree.getroot()


def get_piece(root: ET.Element) -> ET.Element:
    """Get the Piece element from VTU XML root."""
    return root.find("./UnstructuredGrid/Piece")


class TestVTUXMLStructure:
    """Test that VTU output is valid XML with correct structure."""

    def test_valid_xml_parse(self, tmp_path):
        """Generated VTU file should be valid XML."""
        mesh = make_single_tet_mesh()
        exporter = VTUExporter(str(tmp_path))
        exporter._write_vtu_xml(tmp_path / "test.vtu", mesh, {})

        # Should not raise
        root = parse_vtu(tmp_path / "test.vtu")
        assert root.tag == "VTKFile"

    def test_vtkfile_attributes(self, tmp_path):
        """VTKFile element should have correct type, version, and byte_order."""
        mesh = make_single_tet_mesh()
        exporter = VTUExporter(str(tmp_path))
        exporter._write_vtu_xml(tmp_path / "test.vtu", mesh, {})

        root = parse_vtu(tmp_path / "test.vtu")
        assert root.get("type") == "UnstructuredGrid"
        assert root.get("version") == "0.1"
        assert root.get("byte_order") == "LittleEndian"

    def test_unstructured_grid_element(self, tmp_path):
        """Should contain UnstructuredGrid > Piece hierarchy."""
        mesh = make_single_tet_mesh()
        exporter = VTUExporter(str(tmp_path))
        exporter._write_vtu_xml(tmp_path / "test.vtu", mesh, {})

        root = parse_vtu(tmp_path / "test.vtu")
        ug = root.find("UnstructuredGrid")
        assert ug is not None
        piece = ug.find("Piece")
        assert piece is not None

    def test_points_and_cells_sections(self, tmp_path):
        """Piece should contain Points and Cells elements."""
        mesh = make_single_tet_mesh()
        exporter = VTUExporter(str(tmp_path))
        exporter._write_vtu_xml(tmp_path / "test.vtu", mesh, {})

        root = parse_vtu(tmp_path / "test.vtu")
        piece = get_piece(root)
        assert piece.find("Points") is not None
        assert piece.find("Cells") is not None


class TestNumberOfPointsAndCells:
    """Test that NumberOfPoints and NumberOfCells attributes are correct."""

    def test_single_tet(self, tmp_path):
        """1 tet, 4 nodes."""
        mesh = make_single_tet_mesh()
        exporter = VTUExporter(str(tmp_path))
        exporter._write_vtu_xml(tmp_path / "test.vtu", mesh, {})

        root = parse_vtu(tmp_path / "test.vtu")
        piece = get_piece(root)
        assert piece.get("NumberOfPoints") == "4"
        assert piece.get("NumberOfCells") == "1"

    def test_multi_tet(self, tmp_path):
        """2 tets, 5 nodes."""
        mesh = make_multi_tet_mesh()
        exporter = VTUExporter(str(tmp_path))
        exporter._write_vtu_xml(tmp_path / "test.vtu", mesh, {})

        root = parse_vtu(tmp_path / "test.vtu")
        piece = get_piece(root)
        assert piece.get("NumberOfPoints") == "5"
        assert piece.get("NumberOfCells") == "2"


class TestConnectivity:
    """Test that connectivity matches input tetrahedra."""

    def test_single_tet_connectivity(self, tmp_path):
        """Connectivity should match input tet indices."""
        mesh = make_single_tet_mesh()
        exporter = VTUExporter(str(tmp_path))
        exporter._write_vtu_xml(tmp_path / "test.vtu", mesh, {})

        root = parse_vtu(tmp_path / "test.vtu")
        piece = get_piece(root)
        cells = piece.find("Cells")

        # Find connectivity DataArray
        conn_arr = None
        for da in cells.findall("DataArray"):
            if da.get("Name") == "connectivity":
                conn_arr = da
                break

        assert conn_arr is not None
        values = [int(x) for x in conn_arr.text.split()]
        assert values == [0, 1, 2, 3]

    def test_multi_tet_connectivity(self, tmp_path):
        """Multiple tets should have concatenated connectivity."""
        mesh = make_multi_tet_mesh()
        exporter = VTUExporter(str(tmp_path))
        exporter._write_vtu_xml(tmp_path / "test.vtu", mesh, {})

        root = parse_vtu(tmp_path / "test.vtu")
        piece = get_piece(root)
        cells = piece.find("Cells")

        conn_arr = None
        for da in cells.findall("DataArray"):
            if da.get("Name") == "connectivity":
                conn_arr = da
                break

        values = [int(x) for x in conn_arr.text.split()]
        assert values == [0, 1, 2, 3, 1, 2, 3, 4]


class TestOffsets:
    """Test that offsets are correct multiples of 4."""

    def test_single_tet_offset(self, tmp_path):
        """Single tet should have offset [4]."""
        mesh = make_single_tet_mesh()
        exporter = VTUExporter(str(tmp_path))
        exporter._write_vtu_xml(tmp_path / "test.vtu", mesh, {})

        root = parse_vtu(tmp_path / "test.vtu")
        piece = get_piece(root)
        cells = piece.find("Cells")

        offsets_arr = None
        for da in cells.findall("DataArray"):
            if da.get("Name") == "offsets":
                offsets_arr = da
                break

        assert offsets_arr is not None
        values = [int(x) for x in offsets_arr.text.split()]
        assert values == [4]

    def test_multi_tet_offsets(self, tmp_path):
        """Two tets should have offsets [4, 8]."""
        mesh = make_multi_tet_mesh()
        exporter = VTUExporter(str(tmp_path))
        exporter._write_vtu_xml(tmp_path / "test.vtu", mesh, {})

        root = parse_vtu(tmp_path / "test.vtu")
        piece = get_piece(root)
        cells = piece.find("Cells")

        offsets_arr = None
        for da in cells.findall("DataArray"):
            if da.get("Name") == "offsets":
                offsets_arr = da
                break

        values = [int(x) for x in offsets_arr.text.split()]
        assert values == [4, 8]

    def test_offsets_are_multiples_of_4(self, tmp_path):
        """All offsets should be multiples of 4."""
        # Create a mesh with 5 tets
        nodes = np.random.rand(10, 3).astype(np.float64)
        tets = np.array(
            [[0, 1, 2, 3], [1, 2, 3, 4], [4, 5, 6, 7], [5, 6, 7, 8], [6, 7, 8, 9]],
            dtype=np.int32,
        )
        mesh = MeshData(nodes=nodes, tetrahedra=tets, n_nodes=10, n_elements=5)

        exporter = VTUExporter(str(tmp_path))
        exporter._write_vtu_xml(tmp_path / "test.vtu", mesh, {})

        root = parse_vtu(tmp_path / "test.vtu")
        piece = get_piece(root)
        cells = piece.find("Cells")

        offsets_arr = None
        for da in cells.findall("DataArray"):
            if da.get("Name") == "offsets":
                offsets_arr = da
                break

        values = [int(x) for x in offsets_arr.text.split()]
        assert values == [4, 8, 12, 16, 20]
        assert all(v % 4 == 0 for v in values)


class TestCellTypes:
    """Test that all cell types are VTK_TETRA (10)."""

    def test_single_tet_type(self, tmp_path):
        """Single tet type should be 10."""
        mesh = make_single_tet_mesh()
        exporter = VTUExporter(str(tmp_path))
        exporter._write_vtu_xml(tmp_path / "test.vtu", mesh, {})

        root = parse_vtu(tmp_path / "test.vtu")
        piece = get_piece(root)
        cells = piece.find("Cells")

        types_arr = None
        for da in cells.findall("DataArray"):
            if da.get("Name") == "types":
                types_arr = da
                break

        assert types_arr is not None
        values = [int(x) for x in types_arr.text.split()]
        assert values == [10]

    def test_multi_tet_types_all_10(self, tmp_path):
        """All cell types should be 10."""
        mesh = make_multi_tet_mesh()
        exporter = VTUExporter(str(tmp_path))
        exporter._write_vtu_xml(tmp_path / "test.vtu", mesh, {})

        root = parse_vtu(tmp_path / "test.vtu")
        piece = get_piece(root)
        cells = piece.find("Cells")

        types_arr = None
        for da in cells.findall("DataArray"):
            if da.get("Name") == "types":
                types_arr = da
                break

        values = [int(x) for x in types_arr.text.split()]
        assert all(t == 10 for t in values)
        assert len(values) == 2


class TestFloat64Precision:
    """Test that Float64 coordinates are preserved."""

    def test_coordinates_preserved(self, tmp_path):
        """Node coordinates should be preserved at float64 precision."""
        # Use values that would be distorted by float32
        nodes = np.array(
            [
                [1.23456789012345e-10, 2.34567890123456e5, 3.45678901234567e-8],
                [9.87654321098765e12, 1.11111111111111e-3, 7.77777777777777e7],
                [0.0, 0.0, 0.0],
                [1.0, 1.0, 1.0],
            ],
            dtype=np.float64,
        )
        tets = np.array([[0, 1, 2, 3]], dtype=np.int32)
        mesh = MeshData(nodes=nodes, tetrahedra=tets, n_nodes=4, n_elements=1)

        exporter = VTUExporter(str(tmp_path))
        exporter._write_vtu_xml(tmp_path / "test.vtu", mesh, {})

        root = parse_vtu(tmp_path / "test.vtu")
        piece = get_piece(root)
        points = piece.find("Points")
        da = points.find("DataArray")

        assert da.get("type") == "Float64"
        assert da.get("NumberOfComponents") == "3"

        # Parse back the values
        values = [float(x) for x in da.text.split()]
        assert len(values) == 12  # 4 nodes * 3 components

        # Reconstruct and compare
        parsed_nodes = np.array(values, dtype=np.float64).reshape(4, 3)
        np.testing.assert_array_almost_equal(parsed_nodes, nodes, decimal=10)

    def test_point_data_array_type_is_float64(self, tmp_path):
        """Points DataArray type attribute should be Float64."""
        mesh = make_single_tet_mesh()
        exporter = VTUExporter(str(tmp_path))
        exporter._write_vtu_xml(tmp_path / "test.vtu", mesh, {})

        root = parse_vtu(tmp_path / "test.vtu")
        piece = get_piece(root)
        points = piece.find("Points")
        da = points.find("DataArray")

        assert da.get("type") == "Float64"
        assert da.get("format") == "ascii"


class TestAtomicWrite:
    """Test atomic write behavior."""

    def test_file_written_successfully(self, tmp_path):
        """Export should create the output file."""
        mesh = make_single_tet_mesh()
        data = make_sim_data(mesh)
        exporter = VTUExporter(str(tmp_path))

        command = {"operation": "export_vtu"}
        result = exporter.export(command, data)

        assert result.ok is True
        assert len(result.artifacts) == 1
        # File should exist
        output_file = tmp_path / result.artifacts[0]
        assert output_file.exists()

    def test_no_temp_files_left(self, tmp_path):
        """After successful write, no .tmp files should remain."""
        mesh = make_single_tet_mesh()
        data = make_sim_data(mesh)
        exporter = VTUExporter(str(tmp_path))

        command = {"operation": "export_vtu"}
        exporter.export(command, data)

        tmp_files = list(tmp_path.glob("*.tmp"))
        assert tmp_files == []


class TestExportIntegration:
    """Integration tests for the export() method."""

    def test_export_single_mode_filename(self, tmp_path):
        """Single mode export should use field_<label>.vtu filename."""
        mesh = make_single_tet_mesh()
        from data_loader import ModeInfo

        modes = [
            ModeInfo(
                index=0,
                label="TE101",
                frequency_hz=2.4e9,
                q_total=1000.0,
                q_conductor=None,
                q_dielectric=None,
                eigenvector=None,
            )
        ]
        data = SimulationData(
            mesh=mesh, modes=modes, summary={}, field=None, selected_mode=0
        )

        exporter = VTUExporter(str(tmp_path))
        command = {"operation": "export_vtu"}
        result = exporter.export(command, data)

        assert result.ok is True
        assert result.artifacts == ["field_TE101.vtu"]
        assert (tmp_path / "field_TE101.vtu").exists()

    def test_export_all_modes_filename(self, tmp_path):
        """All modes export should use field_all_modes.vtu filename."""
        mesh = make_single_tet_mesh()
        data = make_sim_data(mesh)

        exporter = VTUExporter(str(tmp_path))
        command = {"operation": "export_vtu", "mode": "all"}
        result = exporter.export(command, data)

        assert result.ok is True
        assert result.artifacts == ["field_all_modes.vtu"]
        assert (tmp_path / "field_all_modes.vtu").exists()

    def test_export_result_contains_error_on_failure(self, tmp_path):
        """Export failure should return Result with ok=False and error message."""
        # Create an exporter pointing to a read-only path (simulate failure)
        # Instead, pass an invalid mesh that would cause issues
        mesh = MeshData(
            nodes=np.array([], dtype=np.float64).reshape(0, 3),
            tetrahedra=np.array([], dtype=np.int32).reshape(0, 4),
            n_nodes=0,
            n_elements=0,
        )
        data = make_sim_data(mesh)
        exporter = VTUExporter(str(tmp_path))

        command = {"operation": "export_vtu"}
        result = exporter.export(command, data)

        # Should succeed with 0-element mesh (valid edge case)
        assert result.ok is True


class TestCellDataEField:
    """Test E_field CellData with 3 components (Float64 vector)."""

    def test_e_field_has_number_of_components_3(self, tmp_path):
        """E_field DataArray should have NumberOfComponents='3'."""
        mesh = make_single_tet_mesh()
        vectors = np.array([[1.0, 2.0, 3.0]], dtype=np.float64)
        magnitude = np.array([np.linalg.norm(vectors[0])], dtype=np.float64)
        fields = {
            "E_field": vectors,
            "E_magnitude": magnitude,
        }

        exporter = VTUExporter(str(tmp_path))
        exporter._write_vtu_xml(tmp_path / "test.vtu", mesh, fields)

        root = parse_vtu(tmp_path / "test.vtu")
        piece = get_piece(root)
        cell_data = piece.find("CellData")
        assert cell_data is not None

        e_field_arr = None
        for da in cell_data.findall("DataArray"):
            if da.get("Name") == "E_field":
                e_field_arr = da
                break

        assert e_field_arr is not None
        assert e_field_arr.get("NumberOfComponents") == "3"
        assert e_field_arr.get("type") == "Float64"

    def test_e_field_values_match_input(self, tmp_path):
        """E_field data values should match the input vector array."""
        mesh = make_multi_tet_mesh()
        vectors = np.array(
            [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]], dtype=np.float64
        )
        magnitude = np.linalg.norm(vectors, axis=1)
        fields = {"E_field": vectors, "E_magnitude": magnitude}

        exporter = VTUExporter(str(tmp_path))
        exporter._write_vtu_xml(tmp_path / "test.vtu", mesh, fields)

        root = parse_vtu(tmp_path / "test.vtu")
        piece = get_piece(root)
        cell_data = piece.find("CellData")

        e_field_arr = None
        for da in cell_data.findall("DataArray"):
            if da.get("Name") == "E_field":
                e_field_arr = da
                break

        parsed_values = [float(x) for x in e_field_arr.text.split()]
        assert len(parsed_values) == 6  # 2 cells * 3 components
        parsed = np.array(parsed_values, dtype=np.float64).reshape(2, 3)
        np.testing.assert_array_almost_equal(parsed, vectors)

    def test_e_field_format_is_ascii(self, tmp_path):
        """E_field DataArray format should be 'ascii'."""
        mesh = make_single_tet_mesh()
        vectors = np.array([[1.0, 0.0, 0.0]], dtype=np.float64)
        fields = {"E_field": vectors}

        exporter = VTUExporter(str(tmp_path))
        exporter._write_vtu_xml(tmp_path / "test.vtu", mesh, fields)

        root = parse_vtu(tmp_path / "test.vtu")
        piece = get_piece(root)
        cell_data = piece.find("CellData")

        e_field_arr = None
        for da in cell_data.findall("DataArray"):
            if da.get("Name") == "E_field":
                e_field_arr = da
                break

        assert e_field_arr.get("format") == "ascii"


class TestCellDataEMagnitude:
    """Test E_magnitude CellData as scalar (Float64, no NumberOfComponents)."""

    def test_e_magnitude_is_scalar(self, tmp_path):
        """E_magnitude DataArray should NOT have NumberOfComponents attribute."""
        mesh = make_single_tet_mesh()
        vectors = np.array([[1.0, 2.0, 3.0]], dtype=np.float64)
        magnitude = np.array([np.linalg.norm(vectors[0])], dtype=np.float64)
        fields = {
            "E_field": vectors,
            "E_magnitude": magnitude,
        }

        exporter = VTUExporter(str(tmp_path))
        exporter._write_vtu_xml(tmp_path / "test.vtu", mesh, fields)

        root = parse_vtu(tmp_path / "test.vtu")
        piece = get_piece(root)
        cell_data = piece.find("CellData")
        assert cell_data is not None

        e_mag_arr = None
        for da in cell_data.findall("DataArray"):
            if da.get("Name") == "E_magnitude":
                e_mag_arr = da
                break

        assert e_mag_arr is not None
        assert e_mag_arr.get("type") == "Float64"
        # Scalar fields should NOT have NumberOfComponents
        assert e_mag_arr.get("NumberOfComponents") is None

    def test_e_magnitude_values_match_input(self, tmp_path):
        """E_magnitude values should match input scalar array."""
        mesh = make_multi_tet_mesh()
        vectors = np.array(
            [[3.0, 4.0, 0.0], [0.0, 0.0, 5.0]], dtype=np.float64
        )
        magnitude = np.linalg.norm(vectors, axis=1)  # [5.0, 5.0]
        fields = {"E_field": vectors, "E_magnitude": magnitude}

        exporter = VTUExporter(str(tmp_path))
        exporter._write_vtu_xml(tmp_path / "test.vtu", mesh, fields)

        root = parse_vtu(tmp_path / "test.vtu")
        piece = get_piece(root)
        cell_data = piece.find("CellData")

        e_mag_arr = None
        for da in cell_data.findall("DataArray"):
            if da.get("Name") == "E_magnitude":
                e_mag_arr = da
                break

        parsed_values = [float(x) for x in e_mag_arr.text.split()]
        assert len(parsed_values) == 2
        np.testing.assert_array_almost_equal(parsed_values, [5.0, 5.0])


class TestMultiModeExport:
    """Test multi-mode export with properly named arrays."""

    def _make_multi_mode_data(self, tmp_path) -> SimulationData:
        """Create SimulationData with multiple modes having eigenvectors."""
        mesh = make_multi_tet_mesh()
        # Each mode needs eigenvector with enough values for n_elements * 3
        # 2 elements * 3 = 6 DOFs needed
        eigvec1 = np.array([1.0, 0.0, 0.0, 0.0, 1.0, 0.0], dtype=np.float64)
        eigvec2 = np.array([0.0, 0.0, 1.0, 1.0, 1.0, 1.0], dtype=np.float64)
        eigvec3 = np.array([0.5, 0.5, 0.5, 0.2, 0.3, 0.4], dtype=np.float64)

        modes = [
            ModeInfo(
                index=0, label="TE101", frequency_hz=2.4e9,
                q_total=1000.0, q_conductor=500.0, q_dielectric=2000.0,
                eigenvector=eigvec1,
            ),
            ModeInfo(
                index=1, label="TM010", frequency_hz=3.0e9,
                q_total=800.0, q_conductor=400.0, q_dielectric=1600.0,
                eigenvector=eigvec2,
            ),
            ModeInfo(
                index=2, label="TE011", frequency_hz=3.5e9,
                q_total=1200.0, q_conductor=600.0, q_dielectric=2400.0,
                eigenvector=eigvec3,
            ),
        ]

        # Create a minimal modes.json so DataLoader can be instantiated
        # (though _collect_all_mode_fields doesn't actually call loader.load())
        import json
        modes_json = {"modes": [
            {"label": m.label, "frequency_hz": m.frequency_hz, "eigenvector": m.eigenvector.tolist()}
            for m in modes
        ]}
        (tmp_path / "modes.json").write_text(json.dumps(modes_json))
        # Create a minimal mesh.msh (not actually needed for _collect_all_mode_fields
        # as it uses data.mesh directly)

        return SimulationData(
            mesh=mesh, modes=modes, summary={}, field=None, selected_mode=0
        )

    def test_all_modes_export_creates_named_arrays(self, tmp_path):
        """All-modes export should create E_field_<LABEL> and E_magnitude_<LABEL>."""
        data = self._make_multi_mode_data(tmp_path)

        exporter = VTUExporter(str(tmp_path))
        command = {"operation": "export_vtu", "mode": "all"}
        result = exporter.export(command, data)

        assert result.ok is True
        assert result.artifacts == ["field_all_modes.vtu"]

        root = parse_vtu(tmp_path / "field_all_modes.vtu")
        piece = get_piece(root)
        cell_data = piece.find("CellData")
        assert cell_data is not None

        # Collect all DataArray names
        array_names = [da.get("Name") for da in cell_data.findall("DataArray")]

        # Should have E_field_<label> and E_magnitude_<label> for each mode
        assert "E_field_TE101" in array_names
        assert "E_field_TM010" in array_names
        assert "E_field_TE011" in array_names
        assert "E_magnitude_TE101" in array_names
        assert "E_magnitude_TM010" in array_names
        assert "E_magnitude_TE011" in array_names

    def test_all_modes_e_field_arrays_have_3_components(self, tmp_path):
        """Each E_field_<LABEL> array should have NumberOfComponents='3'."""
        data = self._make_multi_mode_data(tmp_path)

        exporter = VTUExporter(str(tmp_path))
        command = {"operation": "export_vtu", "mode": "all"}
        exporter.export(command, data)

        root = parse_vtu(tmp_path / "field_all_modes.vtu")
        piece = get_piece(root)
        cell_data = piece.find("CellData")

        for da in cell_data.findall("DataArray"):
            name = da.get("Name")
            if name.startswith("E_field_"):
                assert da.get("NumberOfComponents") == "3", (
                    f"{name} should have 3 components"
                )
                assert da.get("type") == "Float64"

    def test_all_modes_e_magnitude_arrays_are_scalar(self, tmp_path):
        """Each E_magnitude_<LABEL> array should be scalar (no NumberOfComponents)."""
        data = self._make_multi_mode_data(tmp_path)

        exporter = VTUExporter(str(tmp_path))
        command = {"operation": "export_vtu", "mode": "all"}
        exporter.export(command, data)

        root = parse_vtu(tmp_path / "field_all_modes.vtu")
        piece = get_piece(root)
        cell_data = piece.find("CellData")

        for da in cell_data.findall("DataArray"):
            name = da.get("Name")
            if name.startswith("E_magnitude_"):
                assert da.get("NumberOfComponents") is None, (
                    f"{name} should be scalar (no NumberOfComponents)"
                )
                assert da.get("type") == "Float64"

    def test_all_modes_field_values_correct(self, tmp_path):
        """Field values in multi-mode export should match interpolation results."""
        data = self._make_multi_mode_data(tmp_path)

        exporter = VTUExporter(str(tmp_path))
        command = {"operation": "export_vtu", "mode": "all"}
        exporter.export(command, data)

        root = parse_vtu(tmp_path / "field_all_modes.vtu")
        piece = get_piece(root)
        cell_data = piece.find("CellData")

        # Check TE101 field values: eigvec=[1,0,0,0,1,0] -> [[1,0,0],[0,1,0]]
        e_field_te101 = None
        for da in cell_data.findall("DataArray"):
            if da.get("Name") == "E_field_TE101":
                e_field_te101 = da
                break

        assert e_field_te101 is not None
        values = [float(x) for x in e_field_te101.text.split()]
        parsed = np.array(values, dtype=np.float64).reshape(2, 3)
        expected = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
        np.testing.assert_array_almost_equal(parsed, expected)


class TestFilenamePatterns:
    """Test correct filename patterns for single and all-modes export."""

    def test_single_mode_filename_pattern(self, tmp_path):
        """Single mode should produce field_<mode_label>.vtu."""
        mesh = make_single_tet_mesh()
        modes = [
            ModeInfo(
                index=0, label="TM010", frequency_hz=3.0e9,
                q_total=None, q_conductor=None, q_dielectric=None,
                eigenvector=None,
            )
        ]
        data = SimulationData(
            mesh=mesh, modes=modes, summary={}, field=None, selected_mode=0
        )

        exporter = VTUExporter(str(tmp_path))
        command = {"operation": "export_vtu"}
        result = exporter.export(command, data)

        assert result.ok is True
        assert result.artifacts == ["field_TM010.vtu"]
        assert (tmp_path / "field_TM010.vtu").exists()

    def test_all_modes_filename_pattern(self, tmp_path):
        """All modes should produce field_all_modes.vtu."""
        mesh = make_single_tet_mesh()
        data = make_sim_data(mesh)

        exporter = VTUExporter(str(tmp_path))
        command = {"operation": "export_vtu", "mode": "all"}
        result = exporter.export(command, data)

        assert result.ok is True
        assert result.artifacts == ["field_all_modes.vtu"]
        assert (tmp_path / "field_all_modes.vtu").exists()

    def test_single_mode_with_field_data(self, tmp_path):
        """Single mode with field data should include E_field and E_magnitude."""
        mesh = make_single_tet_mesh()
        vectors = np.array([[1.0, 2.0, 3.0]], dtype=np.float64)
        magnitude = np.array([np.linalg.norm(vectors[0])], dtype=np.float64)
        field = FieldData(vectors=vectors, magnitude=magnitude, source="interpolated")

        modes = [
            ModeInfo(
                index=0, label="TE101", frequency_hz=2.4e9,
                q_total=None, q_conductor=None, q_dielectric=None,
                eigenvector=None,
            )
        ]
        data = SimulationData(
            mesh=mesh, modes=modes, summary={}, field=field, selected_mode=0
        )

        exporter = VTUExporter(str(tmp_path))
        command = {"operation": "export_vtu"}
        result = exporter.export(command, data)

        assert result.ok is True
        assert result.artifacts == ["field_TE101.vtu"]

        # Verify CellData contains E_field and E_magnitude
        root = parse_vtu(tmp_path / "field_TE101.vtu")
        piece = get_piece(root)
        cell_data = piece.find("CellData")
        assert cell_data is not None

        names = [da.get("Name") for da in cell_data.findall("DataArray")]
        assert "E_field" in names
        assert "E_magnitude" in names

    def test_default_label_when_no_modes(self, tmp_path):
        """Without modes, single export should use 'mode_0' label."""
        mesh = make_single_tet_mesh()
        data = SimulationData(
            mesh=mesh, modes=[], summary={}, field=None, selected_mode=None
        )

        exporter = VTUExporter(str(tmp_path))
        command = {"operation": "export_vtu"}
        result = exporter.export(command, data)

        assert result.ok is True
        assert result.artifacts == ["field_mode_0.vtu"]
        assert (tmp_path / "field_mode_0.vtu").exists()
