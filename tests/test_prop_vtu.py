"""Property-based test: VTU Export Structural Validity.

**Validates: Requirements 5.1, 5.2, 5.6**

Property 1: VTU Export Structural Validity
For any valid tetrahedral mesh (N nodes, M tetrahedra) and field data, the
VTU_Exporter SHALL produce a well-formed XML file where:
  (a) NumberOfPoints equals N
  (b) NumberOfCells equals M
  (c) All connectivity indices are in [0, N-1]
  (d) All cell types are 10 (VTK_TETRA)
  (e) Offsets are strictly increasing multiples of 4

Testing framework: Hypothesis + pytest
"""

from __future__ import annotations

import sys
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st

# Ensure project root is on sys.path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# Add the scripts directory for direct imports (hyphenated dir name)
scripts_dir = project_root / "skills" / "interactive-visualization" / "scripts"
sys.path.insert(0, str(scripts_dir))

from data_loader import MeshData
from vtu_exporter import VTUExporter


# ---------------------------------------------------------------------------
# Hypothesis strategies
# ---------------------------------------------------------------------------


@st.composite
def mesh_strategy(draw):
    """Generate a random valid MeshData with 4-400 nodes and 1-100 tetrahedra.

    Ensures connectivity indices are valid (0-based, within [0, n_nodes-1]).
    """
    n_elements = draw(st.integers(min_value=1, max_value=100))
    # Need at least 4 nodes to form one tetrahedron
    n_nodes = draw(st.integers(min_value=4, max_value=max(4, n_elements * 4)))

    # Random 3D node coordinates
    nodes = np.array(
        draw(
            st.lists(
                st.tuples(
                    st.floats(
                        min_value=-1e6, max_value=1e6,
                        allow_nan=False, allow_infinity=False,
                    ),
                    st.floats(
                        min_value=-1e6, max_value=1e6,
                        allow_nan=False, allow_infinity=False,
                    ),
                    st.floats(
                        min_value=-1e6, max_value=1e6,
                        allow_nan=False, allow_infinity=False,
                    ),
                ),
                min_size=n_nodes,
                max_size=n_nodes,
            )
        ),
        dtype=np.float64,
    )

    # Random tetrahedra connectivity — each row is 4 valid node indices
    tetrahedra = np.array(
        draw(
            st.lists(
                st.tuples(
                    st.integers(min_value=0, max_value=n_nodes - 1),
                    st.integers(min_value=0, max_value=n_nodes - 1),
                    st.integers(min_value=0, max_value=n_nodes - 1),
                    st.integers(min_value=0, max_value=n_nodes - 1),
                ),
                min_size=n_elements,
                max_size=n_elements,
            )
        ),
        dtype=np.int32,
    )

    return MeshData(
        nodes=nodes,
        tetrahedra=tetrahedra,
        n_nodes=n_nodes,
        n_elements=n_elements,
    )


@st.composite
def field_strategy(draw, n_elements):
    """Generate random field data for n_elements cells.

    Returns a dict with optional 'E_field' (n_elements, 3) and
    'E_magnitude' (n_elements,).
    """
    include_fields = draw(st.booleans())
    if not include_fields:
        return {}

    vectors = np.array(
        draw(
            st.lists(
                st.tuples(
                    st.floats(
                        min_value=-1e3, max_value=1e3,
                        allow_nan=False, allow_infinity=False,
                    ),
                    st.floats(
                        min_value=-1e3, max_value=1e3,
                        allow_nan=False, allow_infinity=False,
                    ),
                    st.floats(
                        min_value=-1e3, max_value=1e3,
                        allow_nan=False, allow_infinity=False,
                    ),
                ),
                min_size=n_elements,
                max_size=n_elements,
            )
        ),
        dtype=np.float64,
    )

    magnitude = np.array(
        draw(
            st.lists(
                st.floats(
                    min_value=0.0, max_value=1e3,
                    allow_nan=False, allow_infinity=False,
                ),
                min_size=n_elements,
                max_size=n_elements,
            )
        ),
        dtype=np.float64,
    )

    return {"E_field": vectors, "E_magnitude": magnitude}


@st.composite
def mesh_and_fields_strategy(draw):
    """Generate a random mesh together with compatible field data."""
    mesh = draw(mesh_strategy())
    fields = draw(field_strategy(mesh.n_elements))
    return mesh, fields


# ---------------------------------------------------------------------------
# Property test
# ---------------------------------------------------------------------------


@given(data=mesh_and_fields_strategy())
@settings(max_examples=50, deadline=None)
def test_vtu_structural_validity(data):
    """Property 1: VTU Export Structural Validity.

    **Validates: Requirements 5.1, 5.2, 5.6**

    For any valid tetrahedral mesh and field data, the VTU exporter SHALL
    produce well-formed XML where:
      (a) NumberOfPoints == n_nodes
      (b) NumberOfCells == n_elements
      (c) All connectivity indices are in [0, N-1]
      (d) All cell types == 10 (VTK_TETRA)
      (e) Offsets are strictly increasing multiples of 4
    """
    mesh, fields = data

    # Generate VTU content using the exporter's internal method
    exporter = VTUExporter(run_dir="/tmp/unused")
    xml_content = exporter._generate_vtu_content(mesh, fields)

    # Parse as XML — must be well-formed
    root = ET.fromstring(xml_content)

    # Navigate to <Piece>
    piece = root.find("./UnstructuredGrid/Piece")
    assert piece is not None, "Missing <Piece> element"

    # (a) NumberOfPoints matches n_nodes
    n_points = int(piece.attrib["NumberOfPoints"])
    assert n_points == mesh.n_nodes, (
        f"NumberOfPoints={n_points} != n_nodes={mesh.n_nodes}"
    )

    # (b) NumberOfCells matches n_elements
    n_cells = int(piece.attrib["NumberOfCells"])
    assert n_cells == mesh.n_elements, (
        f"NumberOfCells={n_cells} != n_elements={mesh.n_elements}"
    )

    # Find Cells DataArrays
    cells = piece.find("Cells")
    assert cells is not None, "Missing <Cells> element"

    connectivity_da = None
    offsets_da = None
    types_da = None
    for da in cells.findall("DataArray"):
        name = da.attrib.get("Name", "")
        if name == "connectivity":
            connectivity_da = da
        elif name == "offsets":
            offsets_da = da
        elif name == "types":
            types_da = da

    # (c) All connectivity indices in [0, N-1]
    assert connectivity_da is not None, "Missing connectivity DataArray"
    conn_values = [int(x) for x in connectivity_da.text.split()]
    assert len(conn_values) == n_cells * 4, (
        f"Expected {n_cells * 4} connectivity values, got {len(conn_values)}"
    )
    for idx in conn_values:
        assert 0 <= idx < mesh.n_nodes, (
            f"Connectivity index {idx} out of range [0, {mesh.n_nodes - 1}]"
        )

    # (d) All cell types == 10
    assert types_da is not None, "Missing types DataArray"
    type_values = [int(x) for x in types_da.text.split()]
    assert len(type_values) == n_cells, (
        f"Expected {n_cells} type values, got {len(type_values)}"
    )
    for t in type_values:
        assert t == 10, f"Cell type {t} != 10 (VTK_TETRA)"

    # (e) Offsets are strictly increasing multiples of 4
    assert offsets_da is not None, "Missing offsets DataArray"
    offset_values = [int(x) for x in offsets_da.text.split()]
    assert len(offset_values) == n_cells, (
        f"Expected {n_cells} offset values, got {len(offset_values)}"
    )
    for i, off in enumerate(offset_values):
        expected = 4 * (i + 1)
        assert off == expected, (
            f"Offset[{i}]={off} != expected {expected}"
        )
        if i > 0:
            assert off > offset_values[i - 1], (
                f"Offsets not strictly increasing at index {i}: "
                f"{offset_values[i - 1]} >= {off}"
            )
