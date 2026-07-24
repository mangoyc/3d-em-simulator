"""Unit tests for skills/simulation-orchestrator/scripts/planner.py module.

Tests LLM planning, timeout handling, error handling, missing parameter
detection, and geometry parameter extraction.

Requirements addressed: 4.1, 4.2, 4.6, 4.7, 5.1, 5.5, 5.7
"""

import importlib.util
import sys
from pathlib import Path

# Load planner module from hyphenated directory path
_planner_path = (
    Path(__file__).resolve().parent.parent
    / "skills"
    / "simulation-orchestrator"
    / "scripts"
    / "planner.py"
)
_spec = importlib.util.spec_from_file_location("planner", _planner_path)
_planner = importlib.util.module_from_spec(_spec)
sys.modules["planner"] = _planner
_spec.loader.exec_module(_planner)

ExecutionPlan = _planner.ExecutionPlan
PlannerResult = _planner.PlannerResult
LLMClient = _planner.LLMClient
generate_execution_plan = _planner.generate_execution_plan
validate_plan_parameters = _planner.validate_plan_parameters
identify_missing_parameters = _planner.identify_missing_parameters
extract_geometry_params = _planner.extract_geometry_params


# ---------------------------------------------------------------------------
# Mock LLM Clients for testing
# ---------------------------------------------------------------------------


class MockLLMSuccess(LLMClient):
    """LLM client that returns a valid plan."""

    def generate_plan(self, user_description: str):
        return {
            "name": "test_run",
            "steps": [
                {
                    "skill": "geo",
                    "params": {"type": "box", "w": 0.03, "h": 0.02, "d": 0.04},
                    "output_artifacts": ["geometry.brep"],
                },
                {
                    "skill": "mesh",
                    "params": {"brep_path": "geometry.brep", "nx": 3, "ny": 3, "nz": 3},
                    "output_artifacts": ["mesh.msh"],
                },
                {
                    "skill": "material",
                    "params": {},
                    "output_artifacts": ["material.json"],
                },
                {
                    "skill": "discretize",
                    "params": {"mesh_path": "mesh.msh", "material_path": "material.json"},
                    "output_artifacts": ["matrices.npz"],
                },
                {
                    "skill": "solve",
                    "params": {"matrices_path": "matrices.npz", "ndof": 100, "n_modes": 6},
                    "output_artifacts": ["modes.json"],
                },
                {
                    "skill": "post",
                    "params": {"modes_path": "modes.json"},
                    "output_artifacts": ["post_summary.json", "field.vtk"],
                },
                {
                    "skill": "verify",
                    "params": {
                        "post_summary_path": "post_summary.json",
                        "benchmark": {
                            "name": "TE101_rectangular",
                            "mode": "TE101",
                            "a": 0.03,
                            "b": 0.02,
                            "d": 0.04,
                        },
                    },
                    "output_artifacts": ["verify_report.json"],
                },
            ],
        }


class MockLLMTimeout(LLMClient):
    """LLM client that raises TimeoutError."""

    def generate_plan(self, user_description: str):
        raise TimeoutError("LLM did not respond in time")


class MockLLMUnavailable(LLMClient):
    """LLM client that raises ConnectionError."""

    def generate_plan(self, user_description: str):
        raise ConnectionError("Cannot reach Company_LLM")


class MockLLMInvalidResponse(LLMClient):
    """LLM client that returns invalid data."""

    def generate_plan(self, user_description: str):
        return "not a dict"


class MockLLMEmptySteps(LLMClient):
    """LLM client that returns empty steps."""

    def generate_plan(self, user_description: str):
        return {"name": "empty", "steps": []}


class MockLLMMissingParams(LLMClient):
    """LLM client that returns plan with missing params."""

    def generate_plan(self, user_description: str):
        return {
            "name": "incomplete",
            "steps": [
                {"skill": "geo", "params": {"type": "box", "w": 0.03}},
                {"skill": "solve", "params": {}},
            ],
        }


# ---------------------------------------------------------------------------
# Tests: LLM Timeout & Unavailability (Req 4.7)
# ---------------------------------------------------------------------------


class TestLLMErrorHandling:
    """Tests for LLM service error handling."""

    def test_timeout_returns_error_with_recipe_suggestion(self):
        """Req 4.7: LLM timeout → error suggesting Recipe_YAML."""
        # Use a description with all required info to bypass heuristic checks
        desc = "simulate a 3cm × 2cm × 4cm rectangular cavity with 6 modes"
        result = generate_execution_plan(desc, llm_client=MockLLMTimeout())
        assert not result.success
        assert result.error is not None
        assert "timeout" in result.error.lower()
        assert "Recipe YAML" in result.error

    def test_connection_error_returns_unavailable(self):
        """Req 4.7: LLM unreachable → error suggesting Recipe_YAML."""
        desc = "simulate a 3cm × 2cm × 4cm rectangular cavity with 6 modes"
        result = generate_execution_plan(desc, llm_client=MockLLMUnavailable())
        assert not result.success
        assert result.error is not None
        assert "unavailable" in result.error.lower()
        assert "Recipe YAML" in result.error

    def test_not_implemented_returns_unavailable(self):
        """Default LLMClient (not configured) returns unavailable error."""
        desc = "simulate a 3cm × 2cm × 4cm rectangular cavity with 6 modes"
        result = generate_execution_plan(desc, llm_client=LLMClient())
        assert not result.success
        assert result.error is not None
        assert "unavailable" in result.error.lower()

    def test_invalid_response_format(self):
        """LLM returning non-dict triggers error."""
        desc = "simulate a 3cm × 2cm × 4cm rectangular cavity with 6 modes"
        result = generate_execution_plan(desc, llm_client=MockLLMInvalidResponse())
        assert not result.success
        assert "invalid" in result.error.lower()

    def test_empty_steps_returns_error(self):
        """LLM returning empty steps list triggers error."""
        desc = "simulate a 3cm × 2cm × 4cm rectangular cavity with 6 modes"
        result = generate_execution_plan(desc, llm_client=MockLLMEmptySteps())
        assert not result.success
        assert "empty" in result.error.lower()


# ---------------------------------------------------------------------------
# Tests: Successful Plan Generation (Req 4.1, 4.2)
# ---------------------------------------------------------------------------


class TestSuccessfulPlanGeneration:
    """Tests for successful LLM plan generation."""

    def test_valid_plan_returns_success(self):
        """Req 4.1, 4.2: Valid LLM response → success with ExecutionPlan."""
        desc = "simulate a 3cm × 2cm × 4cm rectangular cavity with 6 modes"
        result = generate_execution_plan(desc, llm_client=MockLLMSuccess())
        assert result.success
        assert result.plan is not None
        assert result.plan.name == "test_run"
        assert len(result.plan.steps) == 7

    def test_plan_contains_ordered_skills(self):
        """Req 4.2: Plan specifies ordered skill sequence."""
        desc = "simulate a 3cm × 2cm × 4cm rectangular cavity with 6 modes"
        result = generate_execution_plan(desc, llm_client=MockLLMSuccess())
        skills = [s["skill"] for s in result.plan.steps]
        assert skills == ["geo", "mesh", "material", "discretize", "solve", "post", "verify"]

    def test_plan_steps_have_params(self):
        """Req 4.2: Each step has params conforming to contract."""
        desc = "simulate a 3cm × 2cm × 4cm rectangular cavity with 6 modes"
        result = generate_execution_plan(desc, llm_client=MockLLMSuccess())
        geo_step = result.plan.steps[0]
        assert geo_step["params"]["type"] == "box"
        assert geo_step["params"]["w"] == 0.03


# ---------------------------------------------------------------------------
# Tests: Input Validation
# ---------------------------------------------------------------------------


class TestInputValidation:
    """Tests for input validation rules."""

    def test_empty_description_returns_error(self):
        result = generate_execution_plan("")
        assert not result.success
        assert "empty" in result.error.lower()

    def test_whitespace_only_returns_error(self):
        result = generate_execution_plan("   ")
        assert not result.success
        assert "empty" in result.error.lower()

    def test_exceeds_2000_chars_returns_error(self):
        """Req 4.1: Input ≤2000 chars."""
        long_desc = "a" * 2001
        result = generate_execution_plan(long_desc)
        assert not result.success
        assert "2000" in result.error


# ---------------------------------------------------------------------------
# Tests: Missing Parameter Detection (Req 5.5)
# ---------------------------------------------------------------------------


class TestMissingParameterDetection:
    """Tests for heuristic missing parameter identification."""

    def test_completely_missing_info(self):
        """All info missing → multiple clarification questions."""
        questions = identify_missing_parameters("run a simulation")
        assert len(questions) >= 2  # at least geometry type and dimensions
        assert any("geometry type" in q.lower() or "type" in q.lower() for q in questions)

    def test_missing_dimensions_for_box(self):
        """Box type detected but no dimensions → ask for dims."""
        questions = identify_missing_parameters("simulate a rectangular cavity")
        assert any("dimension" in q.lower() or "width" in q.lower() for q in questions)

    def test_missing_dimensions_for_cylinder(self):
        """Cylinder type detected but no dimensions → ask for dims."""
        questions = identify_missing_parameters("simulate a cylindrical cavity")
        assert any("radius" in q.lower() or "dimension" in q.lower() for q in questions)

    def test_missing_modes(self):
        """No mode count → ask for modes."""
        questions = identify_missing_parameters("simulate a 3cm × 2cm × 4cm box")
        assert any("mode" in q.lower() for q in questions)

    def test_all_info_present_no_questions(self):
        """All required info present → no questions."""
        desc = "simulate a 3cm × 2cm × 4cm rectangular cavity with 6 modes"
        questions = identify_missing_parameters(desc)
        assert len(questions) == 0

    def test_chinese_box_description(self):
        """Chinese language geometry type detection."""
        questions = identify_missing_parameters("模拟一个矩形腔体")
        # Should detect box type, but ask for dimensions
        assert not any("geometry type" in q.lower() for q in questions)

    def test_clarification_returned_from_generate(self):
        """Req 5.5: Missing params → PlannerResult with clarification questions."""
        result = generate_execution_plan("run a simulation")
        assert not result.success
        assert len(result.clarification_questions) > 0
        assert result.plan is None


# ---------------------------------------------------------------------------
# Tests: Parameter Validation (Req 5.1)
# ---------------------------------------------------------------------------


class TestPlanParameterValidation:
    """Tests for execution plan parameter validation."""

    def test_valid_plan_passes(self):
        """Complete plan with all params passes validation."""
        plan = ExecutionPlan(
            name="test",
            steps=[
                {"skill": "geo", "params": {"type": "box", "w": 0.03, "h": 0.02, "d": 0.04}},
                {"skill": "solve", "params": {"n_modes": 6}},
                {
                    "skill": "verify",
                    "params": {
                        "benchmark": {"name": "TE101", "mode": "TE101", "a": 0.03, "b": 0.02, "d": 0.04}
                    },
                },
            ],
        )
        result = validate_plan_parameters(plan)
        assert result.success

    def test_missing_geo_type_fails(self):
        """Req 5.1: Missing geometry type detected."""
        plan = ExecutionPlan(
            name="test",
            steps=[{"skill": "geo", "params": {"w": 0.03, "h": 0.02, "d": 0.04}}],
        )
        result = validate_plan_parameters(plan)
        assert not result.success
        assert "geo.type" in result.error

    def test_missing_box_dimensions_fails(self):
        """Req 5.1: Missing box dimensions detected."""
        plan = ExecutionPlan(
            name="test",
            steps=[{"skill": "geo", "params": {"type": "box", "w": 0.03}}],
        )
        result = validate_plan_parameters(plan)
        assert not result.success
        assert "geo.h" in result.error or "geo.d" in result.error

    def test_missing_n_modes_fails(self):
        """Req 5.1: Missing n_modes detected."""
        plan = ExecutionPlan(
            name="test",
            steps=[{"skill": "solve", "params": {}}],
        )
        result = validate_plan_parameters(plan)
        assert not result.success
        assert "n_modes" in result.error

    def test_missing_verify_benchmark_fails(self):
        """Req 5.1: Missing benchmark info detected."""
        plan = ExecutionPlan(
            name="test",
            steps=[{"skill": "verify", "params": {}}],
        )
        result = validate_plan_parameters(plan)
        assert not result.success
        assert "benchmark" in result.error

    def test_missing_benchmark_subfields_fails(self):
        """Req 5.1: Missing benchmark sub-fields detected."""
        plan = ExecutionPlan(
            name="test",
            steps=[
                {
                    "skill": "verify",
                    "params": {"benchmark": {"name": "TE101"}},
                }
            ],
        )
        result = validate_plan_parameters(plan)
        assert not result.success
        assert "benchmark" in result.error

    def test_unsupported_geo_type_fails(self):
        plan = ExecutionPlan(
            name="test",
            steps=[{"skill": "geo", "params": {"type": "sphere"}}],
        )
        result = validate_plan_parameters(plan)
        assert not result.success
        assert "unsupported" in result.error.lower()


# ---------------------------------------------------------------------------
# Tests: NL → Geometry Parameter Mapping (Req 5.7)
# ---------------------------------------------------------------------------


class TestGeometryExtraction:
    """Tests for natural language geometry parameter extraction."""

    def test_box_cm_dimensions(self):
        """Req 5.7: '3cm × 2cm × 4cm rectangular' → box with meters."""
        params = extract_geometry_params("a 3cm × 2cm × 4cm rectangular cavity")
        assert params is not None
        assert params["type"] == "box"
        assert abs(params["w"] - 0.03) < 1e-10
        assert abs(params["h"] - 0.02) < 1e-10
        assert abs(params["d"] - 0.04) < 1e-10

    def test_box_mm_dimensions(self):
        """Req 5.7: mm units converted to meters."""
        params = extract_geometry_params("a 30mm x 20mm x 40mm box cavity")
        assert params is not None
        assert params["type"] == "box"
        assert abs(params["w"] - 0.030) < 1e-10
        assert abs(params["h"] - 0.020) < 1e-10
        assert abs(params["d"] - 0.040) < 1e-10

    def test_box_m_dimensions(self):
        """Req 5.7: meter units stay as-is."""
        params = extract_geometry_params("a 0.03m × 0.02m × 0.04m rectangular cavity")
        assert params is not None
        assert abs(params["w"] - 0.03) < 1e-10

    def test_cylinder_detection(self):
        """Req 5.7: cylinder type detection."""
        params = extract_geometry_params("a cylindrical cavity radius=1.5cm height=3cm")
        assert params is not None
        assert params["type"] == "cylinder"
        assert abs(params["r"] - 0.015) < 1e-10
        assert abs(params["h"] - 0.03) < 1e-10

    def test_step_file_detection(self):
        """Req 5.7: STEP file import detection."""
        params = extract_geometry_params("import geometry from model.step")
        assert params is not None
        assert params["type"] == "step"
        assert params["step_path"] == "model.step"

    def test_no_geometry_returns_none(self):
        """No recognizable geometry → None."""
        params = extract_geometry_params("run a simulation please")
        assert params is None

    def test_chinese_box_description(self):
        """Chinese '矩形' detected as box type."""
        params = extract_geometry_params("模拟一个3cm × 2cm × 4cm的矩形腔体")
        assert params is not None
        assert params["type"] == "box"
        assert abs(params["w"] - 0.03) < 1e-10

    def test_dimensions_positive(self):
        """Req 5.7: Extracted dimensions > 0."""
        params = extract_geometry_params("a 3cm × 2cm × 4cm rectangular cavity")
        assert params["w"] > 0
        assert params["h"] > 0
        assert params["d"] > 0


# ---------------------------------------------------------------------------
# Tests: Plan with missing params from LLM (Req 5.1)
# ---------------------------------------------------------------------------


class TestLLMIncompleteResult:
    """Tests for LLM returning plans with missing parameters."""

    def test_missing_params_detected_from_llm(self):
        """Req 5.1: Validate params after LLM returns plan."""
        desc = "simulate a 3cm × 2cm × 4cm rectangular cavity with 6 modes"
        result = generate_execution_plan(desc, llm_client=MockLLMMissingParams())
        assert not result.success
        assert result.error is not None
        assert "Missing" in result.error
