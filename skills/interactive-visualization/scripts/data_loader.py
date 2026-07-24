"""data_loader.py - Data loading layer for the Interactive Visualization skill.

Loads simulation data (mesh, modes, field) from a run directory.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

import numpy as np


class VisualizationError(Exception):
    """Base exception for all visualization skill errors."""

    pass


@dataclass
class MeshData:
    """Parsed tetrahedral mesh data."""

    nodes: np.ndarray  # shape (N, 3), float64 node coordinates
    tetrahedra: np.ndarray  # shape (M, 4), int32, 0-based connectivity
    n_nodes: int
    n_elements: int


@dataclass
class ModeInfo:
    """Single mode information."""

    index: int
    label: str  # e.g. "TE101"
    frequency_hz: float
    q_total: Optional[float]
    q_conductor: Optional[float]
    q_dielectric: Optional[float]
    eigenvector: Optional[np.ndarray]  # shape (ndof,)


@dataclass
class FieldData:
    """Field data from fields.vtk or eigenvector interpolation."""

    vectors: np.ndarray  # shape (n_cells, 3), float64 E-field vectors
    magnitude: np.ndarray  # shape (n_cells,), float64 field magnitude
    source: str  # "vtk" or "interpolated"


@dataclass
class SimulationData:
    """Aggregated simulation data."""

    mesh: MeshData
    modes: List[ModeInfo]
    summary: dict  # raw post_summary.json content
    field: Optional[FieldData]
    selected_mode: Optional[int]  # selected mode index


class DataLoader:
    """Loads simulation data files from a run directory."""

    def __init__(self, run_dir: str):
        self.run_dir = Path(run_dir)

    def load(self, mode_selector=None) -> SimulationData:
        """Load mesh, modes, and field data.

        Priority: fields.vtk > eigenvectors interpolation.
        """
        mesh = self._load_mesh()
        modes = self._load_modes()
        summary = self._load_summary(modes)
        field = self._load_field()

        # Resolve the selected mode
        selected_mode = self.resolve_mode(modes, mode_selector) if modes else None

        # If no field from vtk but mode has eigenvector, interpolate
        if field is None and selected_mode is not None and modes:
            mode = modes[selected_mode]
            if mode.eigenvector is not None:
                field = self.interpolate_field(mesh, mode)

        return SimulationData(
            mesh=mesh,
            modes=modes,
            summary=summary,
            field=field,
            selected_mode=selected_mode,
        )

    def resolve_mode(self, modes: List[ModeInfo], mode_selector) -> int:
        """Resolve a mode selector to a mode index.

        Args:
            modes: List of available modes.
            mode_selector: None (first mode), integer index, or string label.

        Returns:
            Integer index of the selected mode.

        Raises:
            VisualizationError: If label not found or index out of range.
        """
        if mode_selector is None:
            return 0

        if isinstance(mode_selector, int):
            if mode_selector < 0 or mode_selector >= len(modes):
                raise VisualizationError("mode index out of range")
            return mode_selector

        if isinstance(mode_selector, str):
            for i, m in enumerate(modes):
                if m.label == mode_selector:
                    return i
            raise VisualizationError(f"mode not found: {mode_selector}")

        # Fallback: try to treat as int
        try:
            idx = int(mode_selector)
            return self.resolve_mode(modes, idx)
        except (ValueError, TypeError):
            raise VisualizationError(f"mode not found: {mode_selector}")

    def interpolate_field(self, mesh: MeshData, mode: ModeInfo) -> FieldData:
        """Compute field vectors at tetrahedral centroids from eigenvector data.

        Simplified approach: reshape eigenvector to (n_elements, 3) assuming
        3 DOFs per element (Ex, Ey, Ez at centroid). If eigenvector length
        doesn't divide evenly, truncate or zero-pad.

        Args:
            mesh: Parsed mesh data with tetrahedra info.
            mode: Mode info containing eigenvector array.

        Returns:
            FieldData with interpolated vectors and magnitude.
        """
        n_elements = mesh.n_elements
        eigvec = mode.eigenvector

        needed = n_elements * 3
        if len(eigvec) >= needed:
            # Truncate to exact (n_elements, 3)
            raw = eigvec[:needed]
        else:
            # Zero-pad to fill (n_elements, 3)
            raw = np.zeros(needed, dtype=np.float64)
            raw[: len(eigvec)] = eigvec

        vectors = raw.reshape(n_elements, 3)
        magnitude = np.linalg.norm(vectors, axis=1)

        return FieldData(vectors=vectors, magnitude=magnitude, source="interpolated")

    def _load_modes(self) -> List[ModeInfo]:
        """Parse modes.json to extract mode frequencies and eigenvectors.

        Expected format:
            {"modes": [{"frequency_hz": float, "label": str, "eigenvector": [float...]}]}

        Returns:
            List of ModeInfo objects with index, label, frequency, and eigenvector.

        Raises:
            VisualizationError: If modes.json is missing.
        """
        modes_path = self.run_dir / "modes.json"

        if not modes_path.exists():
            raise VisualizationError("modes.json not found")

        with open(modes_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        modes_list = data.get("modes", [])
        modes = []
        for i, entry in enumerate(modes_list):
            # Support both "eigenvector" and "field" key names for eigenvector data
            eigvec = entry.get("eigenvector") or entry.get("field")
            eigvec_arr = None
            if eigvec is not None:
                arr = np.array(eigvec, dtype=np.float64)
                # Only use eigenvector if it has non-zero values
                if np.any(arr != 0.0):
                    eigvec_arr = arr

            # Support both "frequency_hz" and "f" key names for frequency
            freq = entry.get("frequency_hz") or entry.get("f", 0.0)

            modes.append(
                ModeInfo(
                    index=i,
                    label=entry.get("label", f"mode_{i}"),
                    frequency_hz=float(freq),
                    q_total=None,
                    q_conductor=None,
                    q_dielectric=None,
                    eigenvector=eigvec_arr,
                )
            )

        return modes

    def _load_summary(self, modes: Optional[List[ModeInfo]] = None) -> dict:
        """Parse post_summary.json to extract Q-factor data.

        Expected format:
            {"modes": [{"label": str, "frequency_hz": float,
                        "Q_total": float, "Q_conductor": float, "Q_dielectric": float}]}

        If file exists and modes are provided, enriches ModeInfo objects with Q values.

        Args:
            modes: Optional list of ModeInfo to enrich with Q-factor values.

        Returns:
            Raw dict from post_summary.json, or empty dict if file doesn't exist.
        """
        summary_path = self.run_dir / "post_summary.json"

        if not summary_path.exists():
            return {}

        with open(summary_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        # Enrich ModeInfo objects with Q values if modes provided
        if modes is not None:
            summary_modes = data.get("modes", [])
            # Build a lookup by label
            q_lookup = {}
            for entry in summary_modes:
                label = entry.get("label", "")
                q_lookup[label] = entry

            for mode in modes:
                if mode.label in q_lookup:
                    q_entry = q_lookup[mode.label]
                    mode.q_total = q_entry.get("Q_total")
                    mode.q_conductor = q_entry.get("Q_conductor")
                    mode.q_dielectric = q_entry.get("Q_dielectric")
                    # Enrich frequency from summary if not already set
                    if mode.frequency_hz == 0.0:
                        f_val = q_entry.get("frequency_hz") or q_entry.get("f")
                        if f_val:
                            mode.frequency_hz = float(f_val)

        return data

    def _load_field(self) -> Optional[FieldData]:
        """Try to load fields.vtk (VTK legacy ASCII format with VECTORS data).

        fields.vtk has priority over eigenvector interpolation when available.

        Returns:
            FieldData with source="vtk" if file exists and parses successfully,
            None otherwise.
        """
        vtk_path = self.run_dir / "fields.vtk"

        if not vtk_path.exists():
            return None

        return self._parse_vtk_legacy(vtk_path)

    def _parse_vtk_legacy(self, path: Path) -> Optional[FieldData]:
        """Parse VTK legacy ASCII file with CELL_DATA VECTORS.

        Expected format:
            # vtk DataFile Version X.X
            header
            ASCII
            DATASET UNSTRUCTURED_GRID
            ...
            CELL_DATA n
            VECTORS name type
            vx vy vz
            ...

        Returns:
            FieldData or None if parsing fails.
        """
        try:
            with open(path, "r", encoding="utf-8") as f:
                lines = f.readlines()
        except (OSError, UnicodeDecodeError):
            return None

        i = 0
        n_lines = len(lines)
        n_cells = 0
        vectors = None

        while i < n_lines:
            line = lines[i].strip()

            if line.startswith("CELL_DATA"):
                parts = line.split()
                if len(parts) >= 2:
                    n_cells = int(parts[1])
                i += 1

            elif line.startswith("VECTORS"):
                # Read vector data after VECTORS header line
                i += 1
                vec_list = []
                while i < n_lines and len(vec_list) < n_cells:
                    data_line = lines[i].strip()
                    if not data_line or data_line.startswith(
                        ("SCALARS", "VECTORS", "CELL_DATA", "POINT_DATA")
                    ):
                        break
                    parts = data_line.split()
                    # Each line may contain one or more vector triplets
                    j = 0
                    while j + 2 < len(parts) and len(vec_list) < n_cells:
                        try:
                            vx = float(parts[j])
                        except ValueError:
                            vx = 0.0
                        try:
                            vy = float(parts[j + 1])
                        except ValueError:
                            vy = 0.0
                        try:
                            vz = float(parts[j + 2])
                        except ValueError:
                            vz = 0.0
                        vec_list.append([vx, vy, vz])
                        j += 3
                    i += 1

                if vec_list:
                    vectors = np.array(vec_list, dtype=np.float64)
                    break
            else:
                i += 1

        if vectors is None or len(vectors) == 0:
            return None

        magnitude = np.linalg.norm(vectors, axis=1)
        return FieldData(vectors=vectors, magnitude=magnitude, source="vtk")

    def _load_mesh(self) -> MeshData:
        """Parse MSH 2.2 format, extracting nodes and tetrahedra.

        Returns:
            MeshData with float64 node coordinates and 0-based int32
            tetrahedron connectivity.

        Raises:
            VisualizationError: If mesh.msh is missing or has invalid format.
        """
        mesh_path = self.run_dir / "mesh.msh"

        if not mesh_path.exists():
            raise VisualizationError("mesh.msh not found or invalid")

        try:
            return self._parse_msh22(mesh_path)
        except VisualizationError:
            raise
        except Exception as e:
            raise VisualizationError("mesh.msh not found or invalid") from e

    def _parse_msh22(self, path: Path) -> MeshData:
        """Parse a Gmsh MSH 2.2 ASCII file.

        Extracts node coordinates and tetrahedral element connectivity.
        Only element type 4 (4-node tetrahedron) is retained.
        """
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()

        nodes = None
        tetrahedra = None

        i = 0
        n_lines = len(lines)

        while i < n_lines:
            line = lines[i].strip()

            if line == "$Nodes":
                i += 1
                if i >= n_lines:
                    raise VisualizationError("mesh.msh not found or invalid")
                n_nodes = int(lines[i].strip())
                i += 1

                node_coords = np.empty((n_nodes, 3), dtype=np.float64)
                for j in range(n_nodes):
                    if i >= n_lines:
                        raise VisualizationError("mesh.msh not found or invalid")
                    parts = lines[i].strip().split()
                    if len(parts) < 4:
                        raise VisualizationError("mesh.msh not found or invalid")
                    # parts: node_id x y z
                    node_coords[j, 0] = float(parts[1])
                    node_coords[j, 1] = float(parts[2])
                    node_coords[j, 2] = float(parts[3])
                    i += 1

                # Expect $EndNodes
                if i >= n_lines or lines[i].strip() != "$EndNodes":
                    raise VisualizationError("mesh.msh not found or invalid")
                i += 1
                nodes = node_coords

            elif line == "$Elements":
                i += 1
                if i >= n_lines:
                    raise VisualizationError("mesh.msh not found or invalid")
                n_elements = int(lines[i].strip())
                i += 1

                tet_list = []
                for j in range(n_elements):
                    if i >= n_lines:
                        raise VisualizationError("mesh.msh not found or invalid")
                    parts = lines[i].strip().split()
                    if len(parts) < 3:
                        raise VisualizationError("mesh.msh not found or invalid")
                    # parts: elem_id elem_type num_tags [tags...] node1 node2 ...
                    elem_type = int(parts[1])
                    num_tags = int(parts[2])

                    if elem_type == 4:
                        # 4-node tetrahedron
                        node_start = 3 + num_tags
                        if len(parts) < node_start + 4:
                            raise VisualizationError(
                                "mesh.msh not found or invalid"
                            )
                        # Convert from 1-based to 0-based
                        n1 = int(parts[node_start]) - 1
                        n2 = int(parts[node_start + 1]) - 1
                        n3 = int(parts[node_start + 2]) - 1
                        n4 = int(parts[node_start + 3]) - 1
                        tet_list.append([n1, n2, n3, n4])
                    i += 1

                # Expect $EndElements
                if i >= n_lines or lines[i].strip() != "$EndElements":
                    raise VisualizationError("mesh.msh not found or invalid")
                i += 1

                if len(tet_list) == 0:
                    raise VisualizationError("mesh.msh not found or invalid")

                tetrahedra = np.array(tet_list, dtype=np.int32)

            else:
                i += 1

        if nodes is None or tetrahedra is None:
            raise VisualizationError("mesh.msh not found or invalid")

        # Validate all tetrahedra node indices are within valid range [0, n_nodes-1]
        n_nodes = nodes.shape[0]
        if np.any(tetrahedra < 0) or np.any(tetrahedra >= n_nodes):
            raise VisualizationError("mesh.msh not found or invalid")

        return MeshData(
            nodes=nodes,
            tetrahedra=tetrahedra,
            n_nodes=n_nodes,
            n_elements=tetrahedra.shape[0],
        )
