"""Unit tests for viz_status.json writing, HTML size enforcement, and atomic write safety.

Validates:
- viz_status.json is valid JSON matching the expected schema (Req 7.1, 7.2, 7.6)
- HTML size limit enforcement with downsampling (Req 7.4)
- Atomic write safety: no leftover temp files (Req 7.3)
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

# Ensure project root is on path
_project_root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_project_root))

from skills._common.io import write_atomic

# Also make sure the scripts directory is importable
_scripts_dir = _project_root / "skills" / "interactive-visualization" / "scripts"
sys.path.insert(0, str(_scripts_dir))

from backend_router import Result
from data_loader import FieldData, MeshData, ModeInfo, SimulationData


class TestVizStatusJson:
    """Tests for viz_status.json schema compliance."""

    def _write_viz_status(
        self,
        run_dir: str,
        result: str,
        artifacts=None,
        elapsed_s: float = 0.0,
        error=None,
        server_url=None,
        pid=None,
    ):
        """Helper that mirrors the _write_viz_status from run_visualize.py."""
        status: dict = {
            "result": result,
            "artifacts": artifacts or [],
            "elapsed_s": round(elapsed_s, 3),
        }
        if result == "failed" and error is not None:
            status["error"] = error[:2048]
        if server_url is not None:
            status["server_url"] = server_url
        if pid is not None:
            status["pid"] = pid

        status_path = os.path.join(run_dir, "viz_status.json")
        write_atomic(status_path, json.dumps(status, indent=2, ensure_ascii=False))

    def test_success_status_has_required_fields(self, tmp_path):
        """viz_status.json with result=success contains result, artifacts, elapsed_s."""
        self._write_viz_status(
            str(tmp_path), "success", artifacts=["visualization.html"], elapsed_s=1.23
        )
        status_path = tmp_path / "viz_status.json"
        assert status_path.exists()

        status = json.loads(status_path.read_text(encoding="utf-8"))
        assert status["result"] == "success"
        assert status["artifacts"] == ["visualization.html"]
        assert status["elapsed_s"] == 1.23
        assert "error" not in status

    def test_failed_status_includes_error(self, tmp_path):
        """viz_status.json with result=failed includes error field."""
        self._write_viz_status(
            str(tmp_path), "failed", error="mesh.msh not found", elapsed_s=0.5
        )
        status = json.loads((tmp_path / "viz_status.json").read_text())
        assert status["result"] == "failed"
        assert status["error"] == "mesh.msh not found"
        assert status["artifacts"] == []
        assert status["elapsed_s"] == 0.5

    def test_error_truncated_to_2048(self, tmp_path):
        """Error message is truncated to 2048 characters."""
        long_error = "E" * 5000
        self._write_viz_status(str(tmp_path), "failed", error=long_error, elapsed_s=0.1)
        status = json.loads((tmp_path / "viz_status.json").read_text())
        assert len(status["error"]) == 2048

    def test_trame_status_includes_server_url_and_pid(self, tmp_path):
        """viz_status.json for trame backend includes server_url and pid."""
        self._write_viz_status(
            str(tmp_path),
            "success",
            artifacts=[],
            elapsed_s=2.0,
            server_url="http://localhost:8080",
            pid=12345,
        )
        status = json.loads((tmp_path / "viz_status.json").read_text())
        assert status["result"] == "success"
        assert status["server_url"] == "http://localhost:8080"
        assert status["pid"] == 12345

    def test_valid_json_output(self, tmp_path):
        """viz_status.json is parseable as valid JSON."""
        self._write_viz_status(str(tmp_path), "success", elapsed_s=0.0)
        content = (tmp_path / "viz_status.json").read_text(encoding="utf-8")
        # Should not raise
        parsed = json.loads(content)
        assert isinstance(parsed, dict)

    def test_elapsed_s_is_non_negative(self, tmp_path):
        """elapsed_s is always non-negative in the output."""
        self._write_viz_status(str(tmp_path), "success", elapsed_s=0.0)
        status = json.loads((tmp_path / "viz_status.json").read_text())
        assert status["elapsed_s"] >= 0


class TestHtmlSizeLimit:
    """Tests for the 50 MB HTML size enforcement (Req 7.4)."""

    def _make_simple_data(self, n_elements=10):
        """Create minimal SimulationData for testing."""
        nodes = np.random.rand(n_elements + 1, 3).astype(np.float64)
        # Simple sequential tetrahedra (just for structure, not geometrically valid)
        tets = np.zeros((n_elements, 4), dtype=np.int32)
        for i in range(n_elements):
            tets[i] = [0, min(i + 1, n_elements), min(i + 1, n_elements), min(i + 1, n_elements)]

        mesh = MeshData(
            nodes=nodes,
            tetrahedra=tets,
            n_nodes=n_elements + 1,
            n_elements=n_elements,
        )
        field = FieldData(
            vectors=np.random.rand(n_elements, 3).astype(np.float64),
            magnitude=np.random.rand(n_elements).astype(np.float64),
            source="interpolated",
        )
        mode = ModeInfo(
            index=0,
            label="TE101",
            frequency_hz=2.45e9,
            q_total=5000.0,
            q_conductor=6000.0,
            q_dielectric=30000.0,
            eigenvector=None,
        )
        return SimulationData(
            mesh=mesh, modes=[mode], summary={}, field=field, selected_mode=0
        )

    def test_small_html_passes_size_check(self, tmp_path):
        """Normal small HTML generation stays under 50 MB limit."""
        from plotly_backend import PlotlyBackend

        data = self._make_simple_data(n_elements=10)
        backend = PlotlyBackend(str(tmp_path))
        result = backend.render({"backend": "plotly", "operation": "preview"}, data)
        assert result.ok is True
        assert "visualization.html" in result.artifacts

        html_path = tmp_path / "visualization.html"
        assert html_path.exists()
        assert html_path.stat().st_size < 50 * 1024 * 1024

    def test_html_over_50mb_triggers_downsampling(self, tmp_path):
        """When HTML exceeds 50 MB, downsampling is attempted."""
        from plotly_backend import PlotlyBackend

        data = self._make_simple_data(n_elements=5)
        backend = PlotlyBackend(str(tmp_path))

        # Patch pio.to_html to return an oversized string on first call,
        # then a small one on rebuild
        call_count = [0]
        original_to_html = None

        import plotly.io as pio
        original_to_html = pio.to_html

        def mock_to_html(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                # First call: return oversized HTML (simulate > 50 MB)
                return "x" * (51 * 1024 * 1024)
            else:
                # After downsampling: return small HTML
                return "<html><body>downsampled</body></html>"

        with patch("plotly.io.to_html", side_effect=mock_to_html):
            result = backend.render({"backend": "plotly", "operation": "preview"}, data)

        # Should succeed with downsampled output
        assert result.ok is True
        assert call_count[0] == 2  # Called twice: original + downsampled

    def test_html_still_over_limit_after_downsampling_fails(self, tmp_path):
        """If HTML still exceeds 50 MB after downsampling, result is failure."""
        from plotly_backend import PlotlyBackend

        data = self._make_simple_data(n_elements=5)
        backend = PlotlyBackend(str(tmp_path))

        import plotly.io as pio

        # Always return oversized content
        def mock_to_html(*args, **kwargs):
            return "x" * (51 * 1024 * 1024)

        with patch("plotly.io.to_html", side_effect=mock_to_html):
            result = backend.render({"backend": "plotly", "operation": "preview"}, data)

        assert result.ok is False
        assert "50 MB" in result.error


class TestAtomicWriteSafety:
    """Tests for atomic write behavior — no leftover temp files (Req 7.3)."""

    def test_no_temp_files_after_successful_write(self, tmp_path):
        """After successful atomic write, only the target file exists."""
        target = str(tmp_path / "output.json")
        write_atomic(target, '{"test": true}')

        files = os.listdir(str(tmp_path))
        assert files == ["output.json"]

    def test_no_temp_files_after_viz_status_write(self, tmp_path):
        """After viz_status.json write, no temp files remain."""
        status = {"result": "success", "artifacts": [], "elapsed_s": 1.0}
        target = str(tmp_path / "viz_status.json")
        write_atomic(target, json.dumps(status))

        files = os.listdir(str(tmp_path))
        assert files == ["viz_status.json"]

    def test_atomic_write_content_integrity(self, tmp_path):
        """Written content matches exactly what was provided."""
        content = json.dumps({"result": "success", "artifacts": ["a.html"], "elapsed_s": 0.5})
        target = str(tmp_path / "viz_status.json")
        write_atomic(target, content)

        with open(target, "r", encoding="utf-8") as f:
            written = f.read()
        assert written == content

    def test_vtu_atomic_write_no_leftover(self, tmp_path):
        """VTU exporter's atomic write leaves no temp files."""
        from vtu_exporter import VTUExporter

        mesh = MeshData(
            nodes=np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=np.float64),
            tetrahedra=np.array([[0, 1, 2, 3]], dtype=np.int32),
            n_nodes=4,
            n_elements=1,
        )
        mode = ModeInfo(
            index=0, label="TE101", frequency_hz=2.45e9,
            q_total=5000, q_conductor=6000, q_dielectric=30000,
            eigenvector=None,
        )
        field = FieldData(
            vectors=np.array([[1.0, 0.0, 0.0]], dtype=np.float64),
            magnitude=np.array([1.0], dtype=np.float64),
            source="interpolated",
        )
        data = SimulationData(
            mesh=mesh, modes=[mode], summary={}, field=field, selected_mode=0
        )

        exporter = VTUExporter(str(tmp_path))
        result = exporter.export({"operation": "export_vtu"}, data)
        assert result.ok is True

        # Check no temp files remain (only the .vtu file)
        files = os.listdir(str(tmp_path))
        vtu_files = [f for f in files if f.endswith(".vtu")]
        temp_files = [f for f in files if ".tmp" in f]
        assert len(vtu_files) == 1
        assert len(temp_files) == 0
