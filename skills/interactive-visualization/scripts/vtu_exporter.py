"""vtu_exporter.py - VTU XML format exporter for the Interactive Visualization skill.

Generates ParaView-compatible .vtu (VTK Unstructured Grid XML) files using only
Python stdlib + numpy. No pyvista or vtk dependency required.

Requirements addressed:
- 5.1: Export mesh topology and field data to VTU format
- 5.2: Float64 nodes in Points, VTK_TETRA (type=10) in Cells
- 5.3: E_field (3-component Float64) and E_magnitude (scalar Float64) CellData
- 5.4: Multi-mode export with "E_field_MODE" naming convention
- 5.5: Filename patterns field_<mode_label>.vtu and field_all_modes.vtu
- 5.6: Valid VTKFile version attributes and byte order declaration
- 8.3: Only stdlib + numpy, no pyvista/vtk
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, Optional

import numpy as np

try:
    from .backend_router import Result
    from .data_loader import DataLoader, FieldData, MeshData, ModeInfo, SimulationData
except ImportError:
    from backend_router import Result
    from data_loader import DataLoader, FieldData, MeshData, ModeInfo, SimulationData

# Add project root for write_atomic access
_PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from skills._common.io import write_atomic


class VTUExporter:
    """VTU XML format exporter — only depends on numpy + stdlib.

    Generates VTK Unstructured Grid XML (.vtu) files that are compatible
    with ParaView 5.x. Supports tetrahedral meshes (VTK_TETRA, type=10)
    with Float64 coordinate precision.
    """

    def __init__(self, run_dir: str):
        self.run_dir = Path(run_dir)

    def export(self, command: dict, data: SimulationData) -> Result:
        """Export simulation data to .vtu file(s).

        Determines single-mode or all-modes export from the command,
        generates VTU XML content, and writes atomically to run_dir.

        Args:
            command: Visualization command dict with optional 'mode' field.
            data: Loaded simulation data (mesh, modes, field).

        Returns:
            Result indicating success with artifact paths, or failure with error.
        """
        try:
            mesh = data.mesh
            mode_selector = command.get("mode")

            if mode_selector is None or mode_selector == "all":
                # Export all modes into a single file (no mode specified = all)
                fields = self._collect_all_mode_fields(data)
                filename = "field_all_modes.vtu"
            else:
                # Export single mode
                fields = self._collect_single_mode_fields(data)
                mode_label = self._get_mode_label(data)
                filename = f"field_{mode_label}.vtu"

            output_path = self.run_dir / filename
            self._write_vtu_xml(output_path, mesh, fields)

            return Result(ok=True, artifacts=[filename])

        except Exception as e:
            return Result(ok=False, error=str(e)[:2048])

    def _get_mode_label(self, data: SimulationData) -> str:
        """Get the label for the currently selected mode."""
        if data.selected_mode is not None and data.modes:
            return data.modes[data.selected_mode].label
        return "mode_0"

    def _collect_single_mode_fields(self, data: SimulationData) -> Dict[str, np.ndarray]:
        """Collect field data for the currently selected mode.

        Returns:
            Dict mapping field name to numpy array. Empty if no field data.
        """
        fields: Dict[str, np.ndarray] = {}
        if data.field is not None:
            fields["E_field"] = data.field.vectors  # shape (n_cells, 3)
            fields["E_magnitude"] = data.field.magnitude  # shape (n_cells,)
        return fields

    def _collect_all_mode_fields(self, data: SimulationData) -> Dict[str, np.ndarray]:
        """Collect field data for all modes (named E_field_<LABEL> / E_magnitude_<LABEL>).

        Iterates through every mode in the simulation data, computes the field
        for each one using DataLoader.interpolate_field(), and stores them as
        separate CellData arrays with the naming convention:
          - "E_field_<MODE_LABEL>" for 3-component vector
          - "E_magnitude_<MODE_LABEL>" for scalar magnitude

        Returns:
            Dict mapping field names to numpy arrays.
        """
        fields: Dict[str, np.ndarray] = {}

        if not data.modes:
            return fields

        loader = DataLoader(str(self.run_dir))

        for mode in data.modes:
            label = mode.label
            # Compute field for this mode via interpolation or use existing vtk data
            field = self._compute_field_for_mode(data, mode, loader)
            if field is not None:
                fields[f"E_field_{label}"] = field.vectors
                fields[f"E_magnitude_{label}"] = field.magnitude

        return fields

    def _compute_field_for_mode(
        self, data: SimulationData, mode: ModeInfo, loader: DataLoader
    ) -> Optional[FieldData]:
        """Compute field data for a specific mode.

        Uses eigenvector interpolation to calculate field vectors at
        tetrahedral centroids for the given mode.

        Args:
            data: Simulation data containing mesh.
            mode: The mode to compute field for.
            loader: DataLoader instance for interpolation.

        Returns:
            FieldData with vectors and magnitude, or None if no eigenvector.
        """
        if mode.eigenvector is not None:
            return loader.interpolate_field(data.mesh, mode)
        return None

    def _write_vtu_xml(self, path: Path, mesh: MeshData, fields: Dict[str, np.ndarray]):
        """Generate VTU XML and write atomically to path.

        Uses the shared write_atomic utility for atomic write safety.

        Args:
            path: Output file path.
            mesh: Mesh data with nodes and tetrahedra.
            fields: Dict of field name -> numpy array for CellData.
        """
        content = self._generate_vtu_content(mesh, fields)

        # Atomic write via shared utility (temp file + os.replace)
        dir_path = path.parent
        dir_path.mkdir(parents=True, exist_ok=True)

        write_atomic(str(path), content)

    def _generate_vtu_content(self, mesh: MeshData, fields: Dict[str, np.ndarray]) -> str:
        """Build the complete VTU XML content string.

        Generates valid VTK Unstructured Grid XML with:
        - Points: Float64, 3 components (node coordinates)
        - Cells: Int32 connectivity, Int32 offsets, UInt8 types (all VTK_TETRA=10)
        - CellData: optional field arrays

        Args:
            mesh: Mesh data with nodes (N,3) and tetrahedra (M,4).
            fields: Dict of field name -> array for CellData section.

        Returns:
            Complete VTU XML as a string.
        """
        n_points = mesh.n_nodes
        n_cells = mesh.n_elements

        lines = []
        lines.append('<?xml version="1.0"?>')
        lines.append(
            '<VTKFile type="UnstructuredGrid" version="0.1" byte_order="LittleEndian">'
        )
        lines.append("  <UnstructuredGrid>")
        lines.append(
            f'    <Piece NumberOfPoints="{n_points}" NumberOfCells="{n_cells}">'
        )

        # Points section
        lines.append("      <Points>")
        lines.append(
            '        <DataArray type="Float64" NumberOfComponents="3" format="ascii">'
        )
        lines.append(self._format_points(mesh.nodes))
        lines.append("        </DataArray>")
        lines.append("      </Points>")

        # Cells section
        lines.append("      <Cells>")

        # Connectivity
        lines.append(
            '        <DataArray type="Int32" Name="connectivity" format="ascii">'
        )
        lines.append(self._format_connectivity(mesh.tetrahedra))
        lines.append("        </DataArray>")

        # Offsets
        lines.append(
            '        <DataArray type="Int32" Name="offsets" format="ascii">'
        )
        lines.append(self._format_offsets(n_cells))
        lines.append("        </DataArray>")

        # Types
        lines.append(
            '        <DataArray type="UInt8" Name="types" format="ascii">'
        )
        lines.append(self._format_types(n_cells))
        lines.append("        </DataArray>")

        lines.append("      </Cells>")

        # CellData section (if fields provided)
        if fields:
            lines.append("      <CellData>")
            for name, arr in fields.items():
                if arr.ndim == 2 and arr.shape[1] == 3:
                    # Vector field (3 components)
                    lines.append(
                        f'        <DataArray type="Float64" Name="{name}" '
                        f'NumberOfComponents="3" format="ascii">'
                    )
                    lines.append(self._format_vector_field(arr))
                else:
                    # Scalar field
                    lines.append(
                        f'        <DataArray type="Float64" Name="{name}" format="ascii">'
                    )
                    lines.append(self._format_scalar_field(arr))
                lines.append("        </DataArray>")
            lines.append("      </CellData>")

        lines.append("    </Piece>")
        lines.append("  </UnstructuredGrid>")
        lines.append("</VTKFile>")
        lines.append("")  # trailing newline

        return "\n".join(lines)

    def _format_points(self, nodes: np.ndarray) -> str:
        """Format node coordinates as space-separated Float64 values.

        Args:
            nodes: Array of shape (N, 3) with float64 coordinates.

        Returns:
            Indented string with all coordinates.
        """
        # Format each coordinate with full float64 precision
        parts = []
        for row in nodes:
            parts.append(f"          {row[0]:.17g} {row[1]:.17g} {row[2]:.17g}")
        return "\n".join(parts)

    def _format_connectivity(self, tetrahedra: np.ndarray) -> str:
        """Format cell connectivity as space-separated Int32 node indices.

        Args:
            tetrahedra: Array of shape (M, 4) with int32 node indices.

        Returns:
            Indented string with connectivity values.
        """
        parts = []
        for row in tetrahedra:
            parts.append(f"          {row[0]} {row[1]} {row[2]} {row[3]}")
        return "\n".join(parts)

    def _format_offsets(self, n_cells: int) -> str:
        """Format cell offsets (multiples of 4 for tetrahedra).

        Each tetrahedron has 4 nodes, so offsets are 4, 8, 12, ...

        Args:
            n_cells: Number of cells.

        Returns:
            Indented string with offset values.
        """
        offsets = [str(4 * (i + 1)) for i in range(n_cells)]
        return "          " + " ".join(offsets)

    def _format_types(self, n_cells: int) -> str:
        """Format cell types (all VTK_TETRA = 10).

        Args:
            n_cells: Number of cells.

        Returns:
            Indented string with type values.
        """
        types = ["10"] * n_cells
        return "          " + " ".join(types)

    def _format_vector_field(self, arr: np.ndarray) -> str:
        """Format a 3-component vector field array.

        Args:
            arr: Array of shape (n_cells, 3).

        Returns:
            Indented string with vector values.
        """
        parts = []
        for row in arr:
            parts.append(f"          {row[0]:.17g} {row[1]:.17g} {row[2]:.17g}")
        return "\n".join(parts)

    def _format_scalar_field(self, arr: np.ndarray) -> str:
        """Format a scalar field array.

        Args:
            arr: 1D array of shape (n_cells,).

        Returns:
            Indented string with scalar values.
        """
        parts = [f"{v:.17g}" for v in arr.flat]
        return "          " + " ".join(parts)
