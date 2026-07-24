#!/usr/bin/env python3
"""Unit tests for run_orchestrator.py - the orchestrator main entry script.

Tests the integration logic: routing, recipe execution path, NL path,
and report enrichment.
"""

import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

# Add the scripts directory to path
_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent / "skills" / "simulation-orchestrator" / "scripts")
sys.path.insert(0, _SCRIPTS_DIR)

# Add project root
_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
sys.path.insert(0, _PROJECT_ROOT)

from run_orchestrator import (
    main,
    _run_recipe_path,
    _run_nl_path,
    _read_json_safe,
    _enrich_report,
)


class TestReadJsonSafe:
    """Tests for _read_json_safe helper."""

    def test_reads_valid_json(self, tmp_path):
        json_file = tmp_path / "test.json"
        json_file.write_text('{"key": "value"}', encoding="utf-8")
        result = _read_json_safe(str(json_file))
        assert result == {"key": "value"}

    def test_returns_empty_dict_for_missing_file(self):
        result = _read_json_safe("/nonexistent/path/file.json")
        assert result == {}

    def test_returns_empty_dict_for_invalid_json(self, tmp_path):
        json_file = tmp_path / "bad.json"
        json_file.write_text("not valid json {{{", encoding="utf-8")
        result = _read_json_safe(str(json_file))
        assert result == {}


class TestEnrichReport:
    """Tests for report enrichment with simulation results."""

    def test_enriches_with_modes_data(self, tmp_path):
        modes_data = {
            "modes": [
                {"label": "TE101", "frequency_hz": 7.5e9, "q_factor": 12345.6},
                {"label": "TE102", "frequency_hz": 8.2e9, "q_factor": 11000.0},
            ]
        }
        (tmp_path / "modes.json").write_text(
            json.dumps(modes_data), encoding="utf-8"
        )

        base_report = "=== Orchestrator Report ===\nRun: test\nStatus: SUCCESS\n"
        enriched = _enrich_report(str(tmp_path), base_report)

        assert "Resonant Frequencies:" in enriched
        assert "TE101" in enriched
        assert "7500000000.0 Hz" in enriched or "7.5" in enriched
        assert "Q = 12345.6" in enriched

    def test_enriches_with_verify_data(self, tmp_path):
        verify_data = {
            "passed": True,
            "relative_error": 0.00045,
            "reference_freq": 7.5e9,
            "computed_freq": 7.500003e9,
            "tolerance_pct": 0.1,
        }
        (tmp_path / "verify_report.json").write_text(
            json.dumps(verify_data), encoding="utf-8"
        )

        base_report = "=== Orchestrator Report ===\n"
        enriched = _enrich_report(str(tmp_path), base_report)

        assert "Verification:" in enriched
        assert "PASS" in enriched
        assert "0.00045" in enriched

    def test_enriches_with_no_output_files(self, tmp_path):
        base_report = "=== Orchestrator Report ===\n"
        enriched = _enrich_report(str(tmp_path), base_report)

        assert "--- Simulation Results ---" in enriched
        assert "=== End of Report ===" in enriched

    def test_enriches_with_failed_verify(self, tmp_path):
        verify_data = {"passed": False, "relative_error": 0.15}
        (tmp_path / "verify_report.json").write_text(
            json.dumps(verify_data), encoding="utf-8"
        )

        base_report = "=== Report ===\n"
        enriched = _enrich_report(str(tmp_path), base_report)

        assert "FAIL" in enriched


class TestRunRecipePath:
    """Tests for the recipe YAML execution path."""

    def test_missing_file_returns_1(self):
        result = _run_recipe_path("/nonexistent/recipe.yaml")
        assert result == 1

    def test_invalid_recipe_returns_1(self, tmp_path):
        bad_recipe = tmp_path / "bad.yaml"
        bad_recipe.write_text("invalid content no recipe field", encoding="utf-8")
        result = _run_recipe_path(str(bad_recipe))
        assert result == 1

    def test_valid_recipe_attempts_execution(self, tmp_path):
        """A valid recipe should attempt pipeline execution (skills won't exist in test)."""
        recipe = tmp_path / "test.yaml"
        recipe.write_text(
            "recipe: test_box\n"
            "geometry: { type: box, w: 0.03, h: 0.02, d: 0.04 }\n"
            "mesh: { nx: 2, ny: 2, nz: 2 }\n"
            "solve: { n_modes: 6 }\n",
            encoding="utf-8",
        )

        # The pipeline will fail because skill scripts don't exist in test env,
        # but the recipe parsing and parameter mapping should succeed
        result = _run_recipe_path(str(recipe))
        # It will return 1 because skills can't actually execute in test
        assert result == 1

        # Verify that the run directory was created with a report
        run_dir = os.path.join("work", "test_box")
        report_path = os.path.join(run_dir, "orchestrator_report.txt")
        assert os.path.exists(report_path)

        # Clean up
        import shutil
        if os.path.exists("work"):
            shutil.rmtree("work", ignore_errors=True)


class TestRunNLPath:
    """Tests for the natural language execution path."""

    def test_empty_input_returns_1(self):
        result = _run_nl_path("", "work/test")
        assert result == 1

    def test_missing_params_shows_questions(self, capsys):
        result = _run_nl_path("simulate something", "work/test")
        assert result == 1
        captured = capsys.readouterr()
        assert "❓" in captured.out

    def test_too_long_input_returns_1(self):
        result = _run_nl_path("x" * 2001, "work/test")
        assert result == 1


class TestMainEntryPoint:
    """Tests for the main() function argument handling."""

    def test_no_args_prints_usage(self, capsys):
        with patch("sys.argv", ["run_orchestrator.py"]):
            result = main()
        assert result == 1
        captured = capsys.readouterr()
        assert "用法" in captured.err or "run_orchestrator.py" in captured.err

    def test_yaml_input_routes_to_recipe_path(self, capsys):
        with patch("sys.argv", ["run_orchestrator.py", "missing.yaml"]):
            result = main()
        assert result == 1
        captured = capsys.readouterr()
        assert "not found" in captured.err or "Error" in captured.err

    def test_nl_input_routes_to_nl_path(self, capsys):
        with patch("sys.argv", ["run_orchestrator.py", "simulate a box cavity"]):
            result = main()
        assert result == 1
        captured = capsys.readouterr()
        assert "❓" in captured.out
