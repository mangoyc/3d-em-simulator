"""backend_router.py - Backend routing module for the Interactive Visualization skill.

Routes Visualization_Command objects to the appropriate backend (plotly, pyvista,
trame) based on the `backend` and `operation` fields. Performs dependency checks
and reports install instructions when optional packages are missing.

Requirements addressed:
- 4.7: pyvista missing → report install command, only affects pyvista backend
- 4.8: trame backend requested → delegate to TrameBackend
- 8.2: Plotly backend only depends on plotly, numpy, scipy
- 8.3: VTU exporter only uses stdlib + numpy (no pyvista/vtk)
- 8.6: trame missing → report install command, only affects trame backend
"""

from __future__ import annotations

import importlib
import importlib.util
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

# Support both package-relative imports and direct importlib loading
try:
    from .data_loader import SimulationData, VisualizationError
except ImportError:
    from data_loader import SimulationData, VisualizationError


@dataclass
class Result:
    """Outcome of a backend execution."""

    ok: bool
    artifacts: List[str] = field(default_factory=list)  # relative paths to artifacts
    error: Optional[str] = None
    server_url: Optional[str] = None
    pid: Optional[int] = None


def check_dependency(name: str) -> bool:
    """Check whether a Python package is importable.

    Uses importlib.util.find_spec to probe availability without
    actually importing the package into the process.

    Args:
        name: Top-level package name (e.g. "pyvista", "trame").

    Returns:
        True if the package can be found, False otherwise.
    """
    spec = importlib.util.find_spec(name)
    return spec is not None


# Dependency-missing error messages per backend
_INSTALL_MESSAGES = {
    "pyvista": "pyvista not installed, please install: pip install pyvista",
    "trame": "trame not installed, please install: pip install trame trame-vtk trame-vuetify",
}


class BackendRouter:
    """Routes visualization commands to the appropriate backend.

    Accepts a command dict and SimulationData, checks backend availability,
    and dispatches to PlotlyBackend, PyVistaBackend, TrameBackend, or
    VTUExporter as appropriate.
    """

    def __init__(self, run_dir: str):
        self.run_dir = run_dir

    def execute(self, command: dict, data: SimulationData) -> Result:
        """Execute a visualization command by routing to the correct backend.

        Args:
            command: Visualization command dict with at least `backend` and
                     `operation` fields (both optional, defaults to plotly/preview).
            data: Loaded simulation data (mesh, modes, field).

        Returns:
            Result indicating success/failure, produced artifacts, or error info.
        """
        backend = command.get("backend", "plotly")
        operation = command.get("operation", "preview")

        if backend == "plotly":
            return self._route_plotly(command, data)
        elif backend == "pyvista":
            if operation == "export_vtu":
                return self._route_vtu(command, data)
            return self._route_pyvista(command, data)
        elif backend == "trame":
            return self._route_trame(command, data)
        else:
            return Result(ok=False, error=f"unknown backend: {backend}")

    # ------------------------------------------------------------------
    # Private routing methods
    # ------------------------------------------------------------------

    def _route_plotly(self, command: dict, data: SimulationData) -> Result:
        """Route to the Plotly HTML backend.

        Plotly is a required dependency; if missing, the skill entry point
        should have already terminated. Still, we guard here for robustness.
        """
        if not check_dependency("plotly"):
            return Result(ok=False, error="plotly not installed")

        try:
            from .plotly_backend import PlotlyBackend
        except ImportError:
            try:
                from plotly_backend import PlotlyBackend
            except ImportError:
                return Result(ok=False, error="plotly backend module not available yet")

        return PlotlyBackend(self.run_dir).render(command, data)

    def _route_pyvista(self, command: dict, data: SimulationData) -> Result:
        """Route to the PyVista offline analysis backend.

        Returns an error with install instructions if pyvista is not installed.
        """
        if not check_dependency("pyvista"):
            return Result(ok=False, error=_INSTALL_MESSAGES["pyvista"])

        try:
            from .pyvista_backend import PyVistaBackend
        except ImportError:
            try:
                from pyvista_backend import PyVistaBackend
            except ImportError:
                return Result(ok=False, error="pyvista backend module not available yet")

        return PyVistaBackend(self.run_dir).render(command, data)

    def _route_trame(self, command: dict, data: SimulationData) -> Result:
        """Route to the trame Web interactive backend.

        Returns an error with install instructions if trame is not installed.
        Handles start_server, stop_server, and JSON API dispatch operations.
        """
        operation = command.get("operation", "start_server")

        # stop_server and API dispatch don't require trame to be installed
        # (they just send signals or write command files)
        if operation == "stop_server":
            try:
                from .trame_backend import TrameBackend
            except ImportError:
                try:
                    from trame_backend import TrameBackend
                except ImportError:
                    return Result(ok=False, error="trame backend module not available yet")
            return TrameBackend(self.run_dir).dispatch_api(command)

        # For API control operations (set_mode, set_slice, etc.)
        if operation in (
            "set_mode", "set_slice", "set_isosurface",
            "set_camera", "set_field_component", "screenshot",
        ):
            try:
                from .trame_backend import TrameBackend
            except ImportError:
                try:
                    from trame_backend import TrameBackend
                except ImportError:
                    return Result(ok=False, error="trame backend module not available yet")
            return TrameBackend(self.run_dir).dispatch_api(command)

        # start_server requires trame installed
        if not check_dependency("trame"):
            return Result(ok=False, error=_INSTALL_MESSAGES["trame"])

        try:
            from .trame_backend import TrameBackend
        except ImportError:
            try:
                from trame_backend import TrameBackend
            except ImportError:
                return Result(ok=False, error="trame backend module not available yet")

        return TrameBackend(self.run_dir).start(command, data)

    def _route_vtu(self, command: dict, data: SimulationData) -> Result:
        """Route to the VTU exporter.

        VTU export uses only stdlib + numpy (no pyvista/vtk dependency).
        """
        try:
            from .vtu_exporter import VTUExporter
        except ImportError:
            try:
                from vtu_exporter import VTUExporter
            except ImportError:
                return Result(ok=False, error="vtu exporter module not available yet")

        return VTUExporter(self.run_dir).export(command, data)
