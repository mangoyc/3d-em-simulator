#!/usr/bin/env python3
"""planner.py - LLM-based execution plan generation from natural language.

Interfaces with Company_LLM to convert user natural language simulation
descriptions into structured Execution Plans. Provides fallback heuristics
for missing parameter identification when LLM is unavailable.

Requirements addressed:
- 4.1: Call Company_LLM within 30s to generate Execution_Plan from NL (≤2000 chars)
- 4.2: Execution_Plan specifies ordered skill sequence, params, output artifacts
- 4.6: Use Company_LLM for NL understanding and plan generation
- 4.7: LLM unavailable/timeout → error with suggestion to provide Recipe_YAML
- 5.1: Validate required skill params (geometry type+dims, mesh res, n_modes, verify)
- 5.5: Missing geometry type/dims/n_modes → ask clarification questions
- 5.7: Map NL geometry descriptions to geo skill params (type + dims in meters)
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


# ---------------------------------------------------------------------------
# Data Models
# ---------------------------------------------------------------------------


@dataclass
class ExecutionPlan:
    """Structured execution plan representing a simulation workflow.

    Attributes:
        name: Run identifier for the simulation.
        steps: Ordered list of skill execution steps.
            Each step: {"skill": str, "params": dict, "output_artifacts": list}
    """

    name: str
    steps: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class PlannerResult:
    """Result of plan generation attempt.

    Attributes:
        success: True if a valid plan was generated.
        plan: The generated execution plan (if success=True).
        clarification_questions: Questions to ask the user for missing info.
        error: Error message if generation failed.
    """

    success: bool
    plan: Optional[ExecutionPlan] = None
    clarification_questions: List[str] = field(default_factory=list)
    error: Optional[str] = None


# ---------------------------------------------------------------------------
# LLM Client Abstraction
# ---------------------------------------------------------------------------


class LLMClient:
    """Abstract interface to Company_LLM.

    In production, this calls the actual LLM API endpoint.
    For testing, can be subclassed or replaced with a stub/mock.

    Attributes:
        timeout_s: Maximum seconds to wait for LLM response (default 30).
    """

    def __init__(self, timeout_s: float = 30.0) -> None:
        self.timeout_s = timeout_s

    def generate_plan(self, user_description: str) -> Dict[str, Any]:
        """Call Company_LLM to generate an execution plan from natural language.

        Expected return format:
            {
                "name": "<run_identifier>",
                "steps": [
                    {
                        "skill": "geo",
                        "params": {"type": "box", "w": 0.03, "h": 0.02, "d": 0.04},
                        "output_artifacts": ["geometry.brep"]
                    },
                    ...
                ]
            }

        Args:
            user_description: Natural language simulation request (max 2000 chars).

        Returns:
            Dict representing the raw plan from LLM.

        Raises:
            TimeoutError: If LLM doesn't respond within timeout_s.
            ConnectionError: If LLM service is unavailable or unreachable.
        """
        raise NotImplementedError("LLM backend not configured")


# ---------------------------------------------------------------------------
# Parameter Validation (Req 5.1)
# ---------------------------------------------------------------------------

# Required parameters per skill
_REQUIRED_PARAMS = {
    "geo": {
        "box": ["type", "w", "h", "d"],
        "cylinder": ["type", "r", "h"],
        "step": ["type", "step_path"],
    },
    "mesh": [],  # brep_path auto-derived from geo output
    "solve": ["n_modes"],
    "verify": ["benchmark"],
}


def validate_plan_parameters(plan: ExecutionPlan) -> PlannerResult:
    """Validate that all required skill parameters are present in the plan.

    Checks:
    - geo: type specified + required dims for that type
    - mesh: at least brep_path or auto-derivable from geo
    - solve: n_modes present
    - verify: benchmark info present

    Args:
        plan: The execution plan to validate.

    Returns:
        PlannerResult with success=True if valid, or error with missing params.
    """
    missing: List[str] = []

    for step in plan.steps:
        skill = step.get("skill", "")
        params = step.get("params", {})

        if skill == "geo":
            geo_type = params.get("type")
            if not geo_type:
                missing.append("geo.type (geometry type: box, cylinder, or step)")
            elif geo_type in _REQUIRED_PARAMS["geo"]:
                required = _REQUIRED_PARAMS["geo"][geo_type]
                for param in required:
                    if param != "type" and param not in params:
                        missing.append(f"geo.{param}")
            else:
                missing.append(
                    f"geo.type (unsupported type '{geo_type}', "
                    f"expected: box, cylinder, step)"
                )

        elif skill == "solve":
            if "n_modes" not in params:
                missing.append("solve.n_modes (number of modes to compute)")

        elif skill == "verify":
            benchmark = params.get("benchmark")
            if not benchmark:
                missing.append("verify.benchmark (benchmark specification)")
            elif isinstance(benchmark, dict):
                for req_field in ["name", "mode", "a", "b", "d"]:
                    if req_field not in benchmark:
                        missing.append(f"verify.benchmark.{req_field}")

    if missing:
        return PlannerResult(
            success=False,
            error=f"Missing required parameters: {', '.join(missing)}",
        )

    return PlannerResult(success=True, plan=plan)


# ---------------------------------------------------------------------------
# Heuristic Missing Parameter Detection (Req 5.5)
# ---------------------------------------------------------------------------

# Patterns for heuristic geometry detection
_GEOMETRY_KEYWORDS = {
    "box": ["box", "rectangular", "矩形", "长方体", "方形"],
    "cylinder": ["cylinder", "cylindrical", "圆柱", "圆筒"],
    "step": ["step", "STEP", "导入", "import", ".step", ".stp"],
}

_DIMENSION_PATTERNS = [
    # e.g. "3cm × 2cm × 4cm", "30mm x 20mm x 40mm", "0.03m × 0.02m × 0.04m"
    r"(\d+\.?\d*)\s*(mm|cm|m)\s*[×xX*]\s*(\d+\.?\d*)\s*(mm|cm|m)\s*[×xX*]\s*(\d+\.?\d*)\s*(mm|cm|m)",
    # e.g. "width=3cm, height=2cm, depth=4cm"
    r"(?:width|w|宽)\s*[=:]\s*(\d+\.?\d*)\s*(mm|cm|m)",
    # radius for cylinder
    r"(?:radius|r|半径)\s*[=:]\s*(\d+\.?\d*)\s*(mm|cm|m)",
]

_MODE_PATTERNS = [
    r"(\d+)\s*(?:modes?|模式|模态)",
    r"(?:n_modes?|模式数)\s*[=:]\s*(\d+)",
]


def identify_missing_parameters(user_description: str) -> List[str]:
    """Identify parameters likely missing from user's natural language description.

    Uses heuristic keyword matching to determine what information is missing
    and generates specific clarification questions for each gap.

    Checks for:
    - Geometry type (box/cylinder/step)
    - Dimensions (need all relevant dims for the geometry type)
    - Number of modes to solve

    Args:
        user_description: The user's natural language input.

    Returns:
        List of clarification question strings. Empty if all info is present.
    """
    questions: List[str] = []
    desc_lower = user_description.lower()

    # --- Check geometry type ---
    detected_type: Optional[str] = None
    for geo_type, keywords in _GEOMETRY_KEYWORDS.items():
        for kw in keywords:
            if kw.lower() in desc_lower:
                detected_type = geo_type
                break
        if detected_type:
            break

    if not detected_type:
        questions.append(
            "What geometry type would you like? "
            "(box/rectangular cavity, cylindrical cavity, or STEP file import)"
        )

    # --- Check dimensions ---
    has_dimensions = False
    for pattern in _DIMENSION_PATTERNS:
        if re.search(pattern, user_description, re.IGNORECASE):
            has_dimensions = True
            break

    if not has_dimensions and detected_type != "step":
        if detected_type == "box":
            questions.append(
                "What are the cavity dimensions? "
                "Please specify width, height, and depth (e.g., 3cm × 2cm × 4cm)"
            )
        elif detected_type == "cylinder":
            questions.append(
                "What are the cylinder dimensions? "
                "Please specify radius and height (e.g., radius=1.5cm, height=3cm)"
            )
        else:
            questions.append(
                "What are the cavity dimensions? "
                "(e.g., 3cm × 2cm × 4cm for a box, or radius and height for a cylinder)"
            )

    # --- Check number of modes ---
    has_modes = False
    for pattern in _MODE_PATTERNS:
        if re.search(pattern, user_description, re.IGNORECASE):
            has_modes = True
            break

    # Also check for common defaults like "first N modes"
    if not has_modes:
        if re.search(r"first\s+(\d+)", desc_lower):
            has_modes = True

    if not has_modes:
        questions.append(
            "How many resonant modes should be computed? (default: 6)"
        )

    return questions


# ---------------------------------------------------------------------------
# NL → Geometry Parameter Mapping (Req 5.7)
# ---------------------------------------------------------------------------

_UNIT_TO_METERS = {
    "m": 1.0,
    "cm": 0.01,
    "mm": 0.001,
}


def _parse_dimension(value_str: str, unit_str: str) -> float:
    """Convert a dimension string + unit to meters.

    Args:
        value_str: Numeric string (e.g. "3", "0.03").
        unit_str: Unit string (m, cm, mm).

    Returns:
        Dimension value in meters.
    """
    value = float(value_str)
    multiplier = _UNIT_TO_METERS.get(unit_str.lower(), 1.0)
    return value * multiplier


def extract_geometry_params(user_description: str) -> Optional[Dict[str, Any]]:
    """Extract geometry parameters from natural language description.

    Maps descriptions like "a 3cm × 2cm × 4cm rectangular cavity" to
    geo skill parameters: {"type": "box", "w": 0.03, "h": 0.02, "d": 0.04}

    Args:
        user_description: User's natural language input.

    Returns:
        Dict of geo params if extraction succeeded, None otherwise.
    """
    desc_lower = user_description.lower()

    # Detect geometry type
    geo_type: Optional[str] = None
    for gtype, keywords in _GEOMETRY_KEYWORDS.items():
        for kw in keywords:
            if kw.lower() in desc_lower:
                geo_type = gtype
                break
        if geo_type:
            break

    if not geo_type:
        return None

    params: Dict[str, Any] = {"type": geo_type}

    if geo_type == "box":
        # Try to extract 3D dimensions (w × h × d)
        match = re.search(
            r"(\d+\.?\d*)\s*(mm|cm|m)\s*[×xX*]\s*"
            r"(\d+\.?\d*)\s*(mm|cm|m)\s*[×xX*]\s*"
            r"(\d+\.?\d*)\s*(mm|cm|m)",
            user_description,
            re.IGNORECASE,
        )
        if match:
            params["w"] = _parse_dimension(match.group(1), match.group(2))
            params["h"] = _parse_dimension(match.group(3), match.group(4))
            params["d"] = _parse_dimension(match.group(5), match.group(6))

    elif geo_type == "cylinder":
        # Extract radius
        r_match = re.search(
            r"(?:radius|r|半径)\s*[=:]\s*(\d+\.?\d*)\s*(mm|cm|m)",
            user_description,
            re.IGNORECASE,
        )
        if r_match:
            params["r"] = _parse_dimension(r_match.group(1), r_match.group(2))

        # Extract height
        h_match = re.search(
            r"(?:height|h|高度|高)\s*[=:]\s*(\d+\.?\d*)\s*(mm|cm|m)",
            user_description,
            re.IGNORECASE,
        )
        if h_match:
            params["h"] = _parse_dimension(h_match.group(1), h_match.group(2))

    elif geo_type == "step":
        # Extract STEP file path
        path_match = re.search(
            r'["\']?([^\s"\']+\.(?:step|stp))["\']?',
            user_description,
            re.IGNORECASE,
        )
        if path_match:
            params["step_path"] = path_match.group(1)

    return params


# ---------------------------------------------------------------------------
# Main Plan Generation (Req 4.1, 4.2, 4.6, 4.7)
# ---------------------------------------------------------------------------


def generate_execution_plan(
    user_description: str,
    llm_client: Optional[LLMClient] = None,
    timeout_s: float = 30.0,
) -> PlannerResult:
    """Generate an ExecutionPlan from a natural language description.

    Workflow:
    1. Validate input length (≤2000 chars)
    2. Check for missing parameters via heuristics — return clarifications if any
    3. Attempt LLM call (with timeout_s)
    4. On LLM success: validate plan parameters, return plan
    5. On LLM failure: return error suggesting Recipe_YAML

    Args:
        user_description: Natural language simulation request (max 2000 chars).
        llm_client: LLM client instance. If None, uses a default (unconfigured) client.
        timeout_s: Timeout for LLM call in seconds (default 30).

    Returns:
        PlannerResult with:
        - success=True + plan: if LLM generated a valid plan
        - success=False + clarification_questions: if info is missing
        - success=False + error: if LLM failed or plan is invalid
    """
    # Input length validation
    if len(user_description) > 2000:
        return PlannerResult(
            success=False,
            error="Input description exceeds maximum length of 2000 characters.",
        )

    if not user_description.strip():
        return PlannerResult(
            success=False,
            error="Input description is empty.",
        )

    # Heuristic check for missing parameters (Req 5.5)
    missing_questions = identify_missing_parameters(user_description)
    if missing_questions:
        return PlannerResult(
            success=False,
            clarification_questions=missing_questions,
        )

    # Resolve LLM client
    client = llm_client or LLMClient(timeout_s=timeout_s)
    if llm_client is not None:
        client.timeout_s = timeout_s

    # Attempt LLM plan generation (Req 4.1, 4.6)
    start_time = time.monotonic()
    try:
        raw_plan = client.generate_plan(user_description)
    except TimeoutError:
        # Req 4.7: LLM timeout
        return PlannerResult(
            success=False,
            error=(
                "LLM service timeout: Company_LLM did not respond within "
                f"{timeout_s:.0f} seconds. Please provide a Recipe YAML file instead."
            ),
        )
    except ConnectionError:
        # Req 4.7: LLM unreachable
        return PlannerResult(
            success=False,
            error=(
                "LLM service unavailable: cannot reach Company_LLM. "
                "Please provide a Recipe YAML file instead."
            ),
        )
    except NotImplementedError:
        # LLM backend not configured (development/testing scenario)
        return PlannerResult(
            success=False,
            error=(
                "LLM service unavailable: backend not configured. "
                "Please provide a Recipe YAML file instead."
            ),
        )
    except Exception as e:
        # Catch-all for unexpected LLM errors
        return PlannerResult(
            success=False,
            error=(
                f"LLM service error: {str(e)[:256]}. "
                "Please provide a Recipe YAML file instead."
            ),
        )

    elapsed = time.monotonic() - start_time

    # Check if response took too long (defensive — client should enforce timeout)
    if elapsed > timeout_s:
        return PlannerResult(
            success=False,
            error=(
                "LLM service timeout: response took "
                f"{elapsed:.1f}s (limit: {timeout_s:.0f}s). "
                "Please provide a Recipe YAML file instead."
            ),
        )

    # Parse LLM response into ExecutionPlan (Req 4.2)
    if not isinstance(raw_plan, dict):
        return PlannerResult(
            success=False,
            error="LLM returned invalid plan format (expected dict).",
        )

    plan_name = raw_plan.get("name", "unnamed_run")
    steps = raw_plan.get("steps", [])

    if not isinstance(steps, list) or len(steps) == 0:
        return PlannerResult(
            success=False,
            error="LLM returned empty or invalid steps list.",
        )

    if len(steps) > 20:
        return PlannerResult(
            success=False,
            error=f"Execution plan exceeds maximum of 20 steps (got {len(steps)}).",
        )

    plan = ExecutionPlan(name=plan_name, steps=steps)

    # Validate plan parameters (Req 5.1)
    validation_result = validate_plan_parameters(plan)
    return validation_result
