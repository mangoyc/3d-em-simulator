"""plotly_backend.py - Plotly HTML visualization backend.

Generates self-contained HTML files with interactive 3D scenes for cavity
mesh and electromagnetic field visualization. Uses Plotly's Mesh3d for
semi-transparent cavity surface rendering and Cone plots for E-field
vector distribution with magnitude color mapping.

Requirements addressed:
- 3.1: Generate self-contained HTML with 3D interactive scene (CDN plotly.js)
- 3.2: Render cavity mesh outer surface (semi-transparent Mesh3d) and
       selected mode E-field vectors (Cone plot with field-strength color map)
- 3.3: Multi-mode dropdown menu for switching between modes
- 3.4: Mode info panel showing frequency, Q_total, Q_conductor, Q_dielectric
- 3.5: Write HTML to run_dir/visualization.html
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import plotly.graph_objects as go
import plotly.io as pio

# Support both package-relative and direct imports
try:
    from .data_loader import FieldData, MeshData, ModeInfo, SimulationData
    from .backend_router import Result
except ImportError:
    from data_loader import FieldData, MeshData, ModeInfo, SimulationData
    from backend_router import Result

# Add project root for write_atomic access
_PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from skills._common.io import write_atomic


class PlotlyBackend:
    """Plotly HTML visualization backend — zero-dependency preview.

    Generates a self-contained HTML file with:
    - Semi-transparent Mesh3d outer surface of the cavity
    - Cone plot showing E-field vector distribution (color = magnitude)
    - Multi-mode dropdown for switching between modes (Req 3.3)
    - Mode info panel with resonant frequency and Q factors (Req 3.4)
    """

    def __init__(self, run_dir: str):
        self.run_dir = Path(run_dir)

    def render(self, command: dict, data: SimulationData) -> Result:
        """Generate an interactive 3D HTML visualization.

        For single-mode or no-mode data:
          - Mesh3d surface + single Cone trace

        For multi-mode data (len(data.modes) > 1):
          - Mesh3d surface (always visible)
          - One Cone trace per mode (only selected mode visible)
          - Dropdown menu to switch between modes
          - Mode info annotation panel

        Args:
            command: Visualization command dict.
            data: Loaded simulation data.

        Returns:
            Result with ok=True and artifacts=["visualization.html"] on success.
        """
        try:
            mesh = data.mesh
            fig = go.Figure()

            # 1. Extract boundary surface and add Mesh3d trace (always visible)
            i_arr, j_arr, k_arr = self._extract_surface(mesh)
            fig.add_trace(
                go.Mesh3d(
                    x=mesh.nodes[:, 0],
                    y=mesh.nodes[:, 1],
                    z=mesh.nodes[:, 2],
                    i=i_arr,
                    j=j_arr,
                    k=k_arr,
                    opacity=0.3,
                    color="lightblue",
                    name="Cavity Surface",
                    hoverinfo="skip",
                )
            )

            # 2. Determine if multi-mode rendering is needed
            multi_mode = len(data.modes) > 1
            all_mode_fields = self._compute_all_mode_fields(data) if multi_mode else {}

            if multi_mode:
                # --- Multi-mode rendering ---
                centroids = self._compute_centroids(mesh)
                selected_idx = data.selected_mode if data.selected_mode is not None else 0

                # Add one Cone trace per mode
                for mode_idx, mode in enumerate(data.modes):
                    field = all_mode_fields.get(mode_idx)
                    if field is None:
                        # No field data for this mode — add a hidden empty Cone
                        fig.add_trace(
                            go.Cone(
                                x=[0], y=[0], z=[0],
                                u=[0], v=[0], w=[0],
                                visible=(mode_idx == selected_idx),
                                name=f"E-field ({mode.label})",
                                showscale=False,
                            )
                        )
                        continue

                    mag = field.magnitude
                    max_mag = np.max(mag) if len(mag) > 0 else 1.0
                    if max_mag == 0:
                        max_mag = 1.0

                    fig.add_trace(
                        go.Cone(
                            x=centroids[:, 0],
                            y=centroids[:, 1],
                            z=centroids[:, 2],
                            u=field.vectors[:, 0],
                            v=field.vectors[:, 1],
                            w=field.vectors[:, 2],
                            colorscale="Hot",
                            colorbar=dict(title="E-field Magnitude"),
                            sizemode="scaled",
                            sizeref=max_mag * 2,
                            name=f"E-field ({mode.label})",
                            visible=(mode_idx == selected_idx),
                            hoverinfo="text",
                            hovertext=[f"|E|={m:.4g}" for m in mag],
                        )
                    )

                # Build dropdown menu buttons
                n_modes = len(data.modes)
                buttons = []
                for mode_idx, mode in enumerate(data.modes):
                    freq_ghz = mode.frequency_hz / 1e9
                    q_total = mode.q_total if mode.q_total is not None else 0
                    label_text = f"{mode.label} — {freq_ghz:.4g} GHz (Q={q_total:.0f})"

                    # Visibility: trace 0 (mesh) always visible, traces 1..n_modes
                    visibility = [True]  # Mesh3d always visible
                    for j in range(n_modes):
                        visibility.append(j == mode_idx)

                    # Build annotation text for the selected mode info panel
                    info_text = self._build_mode_info_text(mode)

                    buttons.append(
                        dict(
                            label=label_text,
                            method="update",
                            args=[
                                {"visible": visibility},
                                {
                                    "title": f"Cavity Visualization — {mode.label} ({freq_ghz:.4g} GHz)",
                                    "annotations": [self._mode_info_annotation(info_text)],
                                },
                            ],
                        )
                    )

                # Set initial layout with dropdown and info panel
                initial_mode = data.modes[selected_idx]
                initial_info = self._build_mode_info_text(initial_mode)
                initial_freq_ghz = initial_mode.frequency_hz / 1e9

                fig.update_layout(
                    title=f"Cavity Visualization — {initial_mode.label} ({initial_freq_ghz:.4g} GHz)",
                    scene=dict(
                        xaxis_title="X (m)",
                        yaxis_title="Y (m)",
                        zaxis_title="Z (m)",
                        aspectmode="data",
                    ),
                    margin=dict(l=0, r=0, t=80, b=0),
                    updatemenus=[
                        dict(
                            type="dropdown",
                            direction="down",
                            x=0.0,
                            xanchor="left",
                            y=1.15,
                            yanchor="top",
                            showactive=True,
                            active=selected_idx,
                            buttons=buttons,
                        )
                    ],
                    annotations=[self._mode_info_annotation(initial_info)],
                )

            else:
                # --- Single-mode or no-mode rendering (original logic) ---
                if data.field is not None:
                    centroids = self._compute_centroids(mesh)
                    field = data.field

                    mag = field.magnitude
                    max_mag = np.max(mag) if len(mag) > 0 else 1.0
                    if max_mag == 0:
                        max_mag = 1.0

                    fig.add_trace(
                        go.Cone(
                            x=centroids[:, 0],
                            y=centroids[:, 1],
                            z=centroids[:, 2],
                            u=field.vectors[:, 0],
                            v=field.vectors[:, 1],
                            w=field.vectors[:, 2],
                            colorscale="Hot",
                            colorbar=dict(title="E-field Magnitude"),
                            sizemode="scaled",
                            sizeref=max_mag * 2,
                            name="E-field",
                            hoverinfo="text",
                            hovertext=[f"|E|={m:.4g}" for m in mag],
                        )
                    )

                # Layout for single mode
                mode_label = ""
                annotations = []
                if data.selected_mode is not None and data.modes:
                    mode = data.modes[data.selected_mode]
                    mode_label = f" — {mode.label} ({mode.frequency_hz / 1e9:.4g} GHz)"
                    info_text = self._build_mode_info_text(mode)
                    annotations = [self._mode_info_annotation(info_text)]

                fig.update_layout(
                    title=f"Cavity Visualization{mode_label}",
                    scene=dict(
                        xaxis_title="X (m)",
                        yaxis_title="Y (m)",
                        zaxis_title="Z (m)",
                        aspectmode="data",
                    ),
                    margin=dict(l=0, r=0, t=80, b=0),
                    annotations=annotations,
                )

            # Write HTML atomically to run_dir/visualization.html
            html_content = pio.to_html(
                fig, include_plotlyjs="cdn", full_html=True
            )

            # Requirement 7.4: HTML file size SHALL NOT exceed 50 MB
            max_html_bytes = 50 * 1024 * 1024  # 50 MB
            html_bytes = html_content.encode("utf-8") if isinstance(html_content, str) else html_content

            if len(html_bytes) > max_html_bytes:
                # Attempt downsampling: reduce cone markers by decimating centroids
                fig_ds = self._downsample_and_rebuild(data, command, mesh)
                if fig_ds is not None:
                    html_content = pio.to_html(
                        fig_ds, include_plotlyjs="cdn", full_html=True
                    )
                    html_bytes = html_content.encode("utf-8") if isinstance(html_content, str) else html_content

                # If still exceeds 50 MB after downsampling, fail
                if len(html_bytes) > max_html_bytes:
                    return Result(
                        ok=False,
                        error=f"HTML exceeds 50 MB limit ({len(html_bytes)} bytes) even after downsampling",
                    )

            output_path = str(self.run_dir / "visualization.html")
            write_atomic(output_path, html_content)

            return Result(ok=True, artifacts=["visualization.html"])

        except Exception as e:
            return Result(ok=False, error=f"Plotly rendering failed: {e}")

    def _compute_all_mode_fields(
        self, data: SimulationData
    ) -> Dict[int, Optional[FieldData]]:
        """Compute field vectors for all modes that have eigenvectors.

        For multi-mode display, we need field data for each mode so the user
        can switch between them via the dropdown. This method interpolates
        fields at tetrahedral centroids for every mode with an eigenvector.

        If data.field is available (from fields.vtk) and a selected_mode is set,
        that pre-loaded field is used for the selected mode.

        Args:
            data: Loaded simulation data with mesh and modes.

        Returns:
            Dict mapping mode index → FieldData (or None if no eigenvector).
        """
        try:
            from .data_loader import DataLoader
        except ImportError:
            from data_loader import DataLoader

        result: Dict[int, Optional[FieldData]] = {}
        loader = DataLoader(str(self.run_dir))

        for idx, mode in enumerate(data.modes):
            # If this is the selected mode and we already have a pre-loaded field, use it
            if idx == data.selected_mode and data.field is not None:
                result[idx] = data.field
            elif mode.eigenvector is not None:
                result[idx] = loader.interpolate_field(data.mesh, mode)
            else:
                result[idx] = None

        return result

    def _build_mode_info_text(self, mode: ModeInfo) -> str:
        """Build the text content for the mode info panel annotation.

        Shows resonant frequency (GHz), Q_total, Q_conductor, Q_dielectric.

        Args:
            mode: ModeInfo for the mode to display.

        Returns:
            Formatted multi-line string for the annotation.
        """
        freq_ghz = mode.frequency_hz / 1e9
        lines = [
            f"<b>{mode.label}</b>",
            f"Freq: {freq_ghz:.4g} GHz",
        ]
        if mode.q_total is not None:
            lines.append(f"Q_total: {mode.q_total:.0f}")
        if mode.q_conductor is not None:
            lines.append(f"Q_conductor: {mode.q_conductor:.0f}")
        if mode.q_dielectric is not None:
            lines.append(f"Q_dielectric: {mode.q_dielectric:.0f}")
        return "<br>".join(lines)

    def _mode_info_annotation(self, text: str) -> dict:
        """Create a Plotly annotation dict for the mode info panel.

        Placed in the top-right corner of the figure as a text box.

        Args:
            text: HTML-formatted text for the annotation.

        Returns:
            Plotly annotation dict.
        """
        return dict(
            text=text,
            align="left",
            showarrow=False,
            xref="paper",
            yref="paper",
            x=1.0,
            y=1.0,
            xanchor="right",
            yanchor="top",
            bordercolor="black",
            borderwidth=1,
            borderpad=6,
            bgcolor="rgba(255, 255, 255, 0.85)",
            font=dict(size=12),
        )

    def _extract_surface(
        self, mesh: MeshData
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Extract boundary surface triangles from a tetrahedral mesh.

        Algorithm: Each tetrahedron has 4 triangular faces. A face that
        belongs to exactly ONE tetrahedron (non-shared) is a boundary face.
        Sort each face's node indices and count occurrences.

        For tetrahedron with nodes (n0, n1, n2, n3), the 4 faces are:
            (n0, n1, n2), (n0, n1, n3), (n0, n2, n3), (n1, n2, n3)

        Args:
            mesh: MeshData with tetrahedra connectivity.

        Returns:
            Tuple of (i, j, k) arrays where each element is a node index
            forming a triangle vertex. Suitable for Plotly Mesh3d.
        """
        tets = mesh.tetrahedra  # shape (M, 4)

        # Generate all 4 faces per tetrahedron, sorted node indices as keys
        face_counter: Counter = Counter()
        face_map: dict = {}  # sorted_face_tuple -> original (i, j, k) tuple

        for tet in tets:
            n0, n1, n2, n3 = int(tet[0]), int(tet[1]), int(tet[2]), int(tet[3])
            faces = [
                (n0, n1, n2),
                (n0, n1, n3),
                (n0, n2, n3),
                (n1, n2, n3),
            ]
            for face in faces:
                key = tuple(sorted(face))
                face_counter[key] += 1
                if key not in face_map:
                    face_map[key] = face

        # Boundary faces appear exactly once
        boundary_faces = [
            face_map[key] for key, count in face_counter.items() if count == 1
        ]

        if not boundary_faces:
            return np.array([], dtype=np.int32), np.array([], dtype=np.int32), np.array([], dtype=np.int32)

        faces_arr = np.array(boundary_faces, dtype=np.int32)
        return faces_arr[:, 0], faces_arr[:, 1], faces_arr[:, 2]

    def _compute_centroids(self, mesh: MeshData) -> np.ndarray:
        """Compute centroids of all tetrahedral elements.

        The centroid of a tetrahedron is the average of its 4 vertex positions.

        Args:
            mesh: MeshData with nodes and tetrahedra.

        Returns:
            Array of shape (n_elements, 3) with centroid coordinates.
        """
        # Gather all 4 vertices for each tetrahedron: shape (M, 4, 3)
        verts = mesh.nodes[mesh.tetrahedra]
        # Mean across the 4 vertices: shape (M, 3)
        centroids = verts.mean(axis=1)
        return centroids

    def _downsample_and_rebuild(
        self, data: SimulationData, command: dict, mesh: MeshData
    ) -> "go.Figure | None":
        """Rebuild the figure with downsampled cone markers to reduce HTML size.

        Reduces cone count by factor of 2 iteratively (up to 4 rounds) until
        the estimated data volume fits within reason.

        Args:
            data: Simulation data.
            command: Original visualization command.
            mesh: Mesh data.

        Returns:
            A new Plotly Figure with fewer cone markers, or None on failure.
        """
        try:
            fig = go.Figure()

            # Surface mesh (always included, relatively small)
            i_arr, j_arr, k_arr = self._extract_surface(mesh)
            fig.add_trace(
                go.Mesh3d(
                    x=mesh.nodes[:, 0],
                    y=mesh.nodes[:, 1],
                    z=mesh.nodes[:, 2],
                    i=i_arr,
                    j=j_arr,
                    k=k_arr,
                    opacity=0.3,
                    color="lightblue",
                    name="Cavity Surface",
                    hoverinfo="skip",
                )
            )

            centroids = self._compute_centroids(mesh)
            n_cells = len(centroids)

            # Downsample factor: keep at most 1/4 of original cells
            step = max(1, n_cells // (n_cells // 4)) if n_cells > 4 else 1
            step = 4  # aggressive: keep 25% of cone markers
            indices = np.arange(0, n_cells, step)
            ds_centroids = centroids[indices]

            if data.field is not None:
                field = data.field
                ds_vectors = field.vectors[indices]
                ds_mag = field.magnitude[indices]
                max_mag = np.max(ds_mag) if len(ds_mag) > 0 else 1.0
                if max_mag == 0:
                    max_mag = 1.0

                fig.add_trace(
                    go.Cone(
                        x=ds_centroids[:, 0],
                        y=ds_centroids[:, 1],
                        z=ds_centroids[:, 2],
                        u=ds_vectors[:, 0],
                        v=ds_vectors[:, 1],
                        w=ds_vectors[:, 2],
                        colorscale="Hot",
                        colorbar=dict(title="E-field Magnitude"),
                        sizemode="scaled",
                        sizeref=max_mag * 2,
                        name="E-field (downsampled)",
                    )
                )

            fig.update_layout(
                title="Cavity Visualization (downsampled)",
                scene=dict(
                    xaxis_title="X (m)",
                    yaxis_title="Y (m)",
                    zaxis_title="Z (m)",
                    aspectmode="data",
                ),
                margin=dict(l=0, r=0, t=80, b=0),
            )

            return fig
        except Exception:
            return None
