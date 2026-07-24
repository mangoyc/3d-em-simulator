"""Unit tests for the confirm module (user confirmation workflow).

Tests the plan presentation, iterative confirmation loop, and YAML export
functionality with mocked user response and plan regeneration callbacks.

Requirements validated: 4.3, 4.4, 4.8
"""

import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest
import yaml

# ---------------------------------------------------------------------------
# Import confirm module directly (directory name has hyphen, can't use dotted import)
# ---------------------------------------------------------------------------
_confirm_path = (
    Path(__file__).parent.parent
    / "skills"
    / "simulation-orchestrator"
    / "scripts"
    / "confirm.py"
)
_spec = importlib.util.spec_from_file_location("confirm", str(_confirm_path))
confirm_mod = importlib.util.module_from_spec(_spec)
sys.modules["confirm"] = confirm_mod
_spec.loader.exec_module(confirm_mod)

ConfirmationResult = confirm_mod.ConfirmationResult
MAX_ITERATIONS = confirm_mod.MAX_ITERATIONS
format_plan_summary = confirm_mod.format_plan_summary
confirm_plan = confirm_mod.confirm_plan
export_recipe_yaml = confirm_mod.export_recipe_yaml


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def sample_plan():
    """A minimal valid execution plan for testing."""
    return {
        "name": "box_te101",
        "steps": [
            {
                "skill": "geo",
                "params": {"type": "box", "w": 0.03, "h": 0.02, "d": 0.04},
                "output_artifacts": ["geometry.brep"],
            },
            {
                "skill": "mesh",
                "params": {"brep_path": "geometry.brep", "nx": 3, "ny": 3, "nz": 3},
                "output_artifacts": ["mesh.msh", "mesh_meta.json"],
            },
            {
                "skill": "solve",
                "params": {"matrices_path": "matrices.npz", "ndof": 100, "n_modes": 6},
                "output_artifacts": ["modes.json"],
            },
        ],
    }


@pytest.fixture
def run_dir(tmp_path):
    """Temporary run directory for YAML export."""
    rd = tmp_path / "work" / "test_run"
    rd.mkdir(parents=True)
    return str(rd)


# ---------------------------------------------------------------------------
# Tests: format_plan_summary
# ---------------------------------------------------------------------------


class TestFormatPlanSummary:
    """Tests for plan summary formatting (Req 4.3)."""

    def test_includes_plan_name(self, sample_plan):
        summary = format_plan_summary(sample_plan)
        assert "box_te101" in summary

    def test_includes_step_count(self, sample_plan):
        summary = format_plan_summary(sample_plan)
        assert "3" in summary

    def test_includes_skill_names(self, sample_plan):
        summary = format_plan_summary(sample_plan)
        assert "geo" in summary
        assert "mesh" in summary
        assert "solve" in summary

    def test_includes_parameters(self, sample_plan):
        summary = format_plan_summary(sample_plan)
        assert "type: box" in summary
        assert "w: 0.03" in summary

    def test_includes_output_artifacts(self, sample_plan):
        summary = format_plan_summary(sample_plan)
        assert "geometry.brep" in summary
        assert "mesh.msh" in summary

    def test_empty_plan(self):
        summary = format_plan_summary({"name": "empty", "steps": []})
        assert "empty" in summary
        assert "0" in summary

    def test_step_with_no_params(self):
        plan = {
            "name": "minimal",
            "steps": [{"skill": "material", "params": {}}],
        }
        summary = format_plan_summary(plan)
        assert "material" in summary
        assert "默认" in summary

    def test_custom_timeout_shown(self):
        plan = {
            "name": "custom_timeout",
            "steps": [
                {"skill": "solve", "params": {"n_modes": 6}, "timeout_s": 600}
            ],
        }
        summary = format_plan_summary(plan)
        assert "600" in summary


# ---------------------------------------------------------------------------
# Tests: confirm_plan — user confirms immediately
# ---------------------------------------------------------------------------


class TestConfirmPlanAccepted:
    """Tests for immediate plan confirmation (Req 4.3)."""

    def test_user_confirms_yes(self, sample_plan, run_dir):
        """User typing 'yes' immediately confirms the plan."""
        result = confirm_plan(
            plan=sample_plan,
            get_user_response=lambda _prompt: "yes",
            regenerate_plan=lambda _fb, _p: _p,
            run_dir=run_dir,
        )
        assert result.confirmed is True
        assert result.plan == sample_plan
        assert result.reason == "confirmed"
        assert result.iterations_used == 1
        assert result.exported_yaml_path is None

    def test_user_confirms_yes_case_insensitive(self, sample_plan, run_dir):
        """Confirmation is case-insensitive."""
        result = confirm_plan(
            plan=sample_plan,
            get_user_response=lambda _prompt: "YES",
            regenerate_plan=lambda _fb, _p: _p,
            run_dir=run_dir,
        )
        assert result.confirmed is True
        assert result.reason == "confirmed"

    def test_user_confirms_yes_with_whitespace(self, sample_plan, run_dir):
        """Leading/trailing whitespace in 'yes' is handled."""
        result = confirm_plan(
            plan=sample_plan,
            get_user_response=lambda _prompt: "  yes  ",
            regenerate_plan=lambda _fb, _p: _p,
            run_dir=run_dir,
        )
        assert result.confirmed is True


# ---------------------------------------------------------------------------
# Tests: confirm_plan — user cancels
# ---------------------------------------------------------------------------


class TestConfirmPlanCancelled:
    """Tests for user cancellation."""

    def test_user_cancels(self, sample_plan, run_dir):
        """User typing 'cancel' terminates the workflow."""
        result = confirm_plan(
            plan=sample_plan,
            get_user_response=lambda _prompt: "cancel",
            regenerate_plan=lambda _fb, _p: _p,
            run_dir=run_dir,
        )
        assert result.confirmed is False
        assert result.reason == "user_cancelled"
        assert result.iterations_used == 1
        assert result.exported_yaml_path is None


# ---------------------------------------------------------------------------
# Tests: confirm_plan — modification iterations (Req 4.4)
# ---------------------------------------------------------------------------


class TestConfirmPlanModifications:
    """Tests for plan modification iterations."""

    def test_single_modification_then_confirm(self, sample_plan, run_dir):
        """User modifies once, then confirms on second round."""
        responses = iter(["把网格分辨率改为 5x5x5", "yes"])

        def get_response(_prompt):
            return next(responses)

        def regenerate(feedback, current_plan):
            new_plan = dict(current_plan)
            new_plan["steps"] = list(current_plan["steps"])
            new_plan["steps"][1] = {
                "skill": "mesh",
                "params": {"brep_path": "geometry.brep", "nx": 5, "ny": 5, "nz": 5},
                "output_artifacts": ["mesh.msh"],
            }
            return new_plan

        result = confirm_plan(
            plan=sample_plan,
            get_user_response=get_response,
            regenerate_plan=regenerate,
            run_dir=run_dir,
        )

        assert result.confirmed is True
        assert result.reason == "confirmed"
        assert result.iterations_used == 2
        # Plan was regenerated with updated mesh params
        assert result.plan["steps"][1]["params"]["nx"] == 5

    def test_multiple_modifications_then_confirm(self, sample_plan, run_dir):
        """User modifies 3 times, then confirms on 4th round."""
        call_count = [0]

        def get_response(_prompt):
            call_count[0] += 1
            if call_count[0] <= 3:
                return f"修改第{call_count[0]}次"
            return "yes"

        regenerate_count = [0]

        def regenerate(feedback, current_plan):
            regenerate_count[0] += 1
            return current_plan

        result = confirm_plan(
            plan=sample_plan,
            get_user_response=get_response,
            regenerate_plan=regenerate,
            run_dir=run_dir,
        )

        assert result.confirmed is True
        assert result.iterations_used == 4
        assert regenerate_count[0] == 3

    def test_regenerate_receives_feedback_and_plan(self, sample_plan, run_dir):
        """regenerate_plan callback receives user feedback and current plan."""
        received_feedback = []
        received_plans = []

        responses = iter(["增加一个后处理步骤", "yes"])

        def get_response(_prompt):
            return next(responses)

        def regenerate(feedback, current_plan):
            received_feedback.append(feedback)
            received_plans.append(current_plan)
            return current_plan

        confirm_plan(
            plan=sample_plan,
            get_user_response=get_response,
            regenerate_plan=regenerate,
            run_dir=run_dir,
        )

        assert received_feedback == ["增加一个后处理步骤"]
        assert received_plans[0] == sample_plan


# ---------------------------------------------------------------------------
# Tests: confirm_plan — max iterations exceeded (Req 4.8)
# ---------------------------------------------------------------------------


class TestConfirmPlanMaxIterations:
    """Tests for max iteration termination with YAML export."""

    def test_max_iterations_exports_yaml(self, sample_plan, run_dir):
        """After 5 rounds without confirmation, exports Recipe YAML."""
        result = confirm_plan(
            plan=sample_plan,
            get_user_response=lambda _prompt: "不，再改",
            regenerate_plan=lambda _fb, _p: _p,
            run_dir=run_dir,
        )

        assert result.confirmed is False
        assert result.reason == "max_iterations"
        assert result.iterations_used == MAX_ITERATIONS
        assert result.exported_yaml_path is not None
        assert os.path.exists(result.exported_yaml_path)

    def test_max_iterations_value_is_5(self):
        """MAX_ITERATIONS constant equals 5 per requirements."""
        assert MAX_ITERATIONS == 5

    def test_exported_yaml_is_valid(self, sample_plan, run_dir):
        """The exported YAML file is parseable and contains expected fields."""
        result = confirm_plan(
            plan=sample_plan,
            get_user_response=lambda _prompt: "再改",
            regenerate_plan=lambda _fb, _p: _p,
            run_dir=run_dir,
        )

        with open(result.exported_yaml_path, "r", encoding="utf-8") as f:
            recipe = yaml.safe_load(f)

        assert recipe["recipe"] == "box_te101"
        assert "geometry" in recipe
        assert recipe["geometry"]["type"] == "box"

    def test_max_iterations_regenerates_plan_each_round(self, sample_plan, run_dir):
        """regenerate_plan is called exactly 5 times during max iteration run."""
        regen_count = [0]

        def regenerate(feedback, current_plan):
            regen_count[0] += 1
            return current_plan

        confirm_plan(
            plan=sample_plan,
            get_user_response=lambda _prompt: "修改",
            regenerate_plan=regenerate,
            run_dir=run_dir,
        )

        assert regen_count[0] == MAX_ITERATIONS

    def test_confirm_on_last_iteration(self, sample_plan, run_dir):
        """Confirming on the 5th (last) iteration still succeeds."""
        call_count = [0]

        def get_response(_prompt):
            call_count[0] += 1
            if call_count[0] < MAX_ITERATIONS:
                return "继续修改"
            return "yes"

        result = confirm_plan(
            plan=sample_plan,
            get_user_response=get_response,
            regenerate_plan=lambda _fb, _p: _p,
            run_dir=run_dir,
        )

        assert result.confirmed is True
        assert result.iterations_used == MAX_ITERATIONS
        assert result.exported_yaml_path is None


# ---------------------------------------------------------------------------
# Tests: export_recipe_yaml
# ---------------------------------------------------------------------------


class TestExportRecipeYaml:
    """Tests for Recipe YAML export functionality."""

    def test_creates_yaml_file(self, sample_plan, run_dir):
        path = export_recipe_yaml(sample_plan, run_dir)
        assert os.path.exists(path)
        assert path.endswith(".yaml")

    def test_yaml_contains_recipe_name(self, sample_plan, run_dir):
        path = export_recipe_yaml(sample_plan, run_dir)
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        assert data["recipe"] == "box_te101"

    def test_yaml_maps_geo_to_geometry(self, sample_plan, run_dir):
        path = export_recipe_yaml(sample_plan, run_dir)
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        assert data["geometry"]["type"] == "box"
        assert data["geometry"]["w"] == 0.03

    def test_yaml_maps_mesh_params_without_paths(self, sample_plan, run_dir):
        path = export_recipe_yaml(sample_plan, run_dir)
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        assert "mesh" in data
        # brep_path should be excluded (it's a runtime artifact path)
        assert "brep_path" not in data["mesh"]
        assert data["mesh"]["nx"] == 3

    def test_yaml_maps_solve_params_without_runtime_paths(self, sample_plan, run_dir):
        path = export_recipe_yaml(sample_plan, run_dir)
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        assert "solve" in data
        # matrices_path and ndof should be excluded (runtime)
        assert "matrices_path" not in data["solve"]
        assert "ndof" not in data["solve"]
        assert data["solve"]["n_modes"] == 6

    def test_full_plan_yaml_export(self, run_dir):
        """Test exporting a complete plan with all skill types."""
        full_plan = {
            "name": "cylinder_te111",
            "steps": [
                {"skill": "geo", "params": {"type": "cylinder", "r": 0.01, "h": 0.03}},
                {"skill": "mesh", "params": {"brep_path": "geometry.brep", "nx": 4, "ny": 4, "nz": 4}},
                {"skill": "material", "params": {}},
                {"skill": "discretize", "params": {"mesh_path": "mesh.msh", "material_path": "material.json"}},
                {"skill": "solve", "params": {"matrices_path": "matrices.npz", "ndof": 200, "n_modes": 8}},
                {"skill": "post", "params": {"modes_path": "modes.json"}},
                {
                    "skill": "verify",
                    "params": {
                        "post_summary_path": "post_summary.json",
                        "benchmark": {"name": "TE111", "mode": "TE111", "a": 0.01, "b": 0.01, "d": 0.03},
                        "tol_pct": 0.1,
                    },
                },
            ],
        }
        path = export_recipe_yaml(full_plan, run_dir)
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)

        assert data["recipe"] == "cylinder_te111"
        assert data["geometry"]["type"] == "cylinder"
        assert data["mesh"]["nx"] == 4
        assert data["solve"]["n_modes"] == 8
        assert data["verify"]["benchmark"]["name"] == "TE111"

    def test_creates_output_dir_if_missing(self, tmp_path):
        """export_recipe_yaml creates the output directory if needed."""
        nonexistent_dir = str(tmp_path / "new" / "subdir")
        plan = {"name": "test", "steps": []}
        path = export_recipe_yaml(plan, nonexistent_dir)
        assert os.path.exists(path)

    def test_returns_absolute_path(self, sample_plan, run_dir):
        path = export_recipe_yaml(sample_plan, run_dir)
        assert os.path.isabs(path)
