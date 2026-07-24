#!/usr/bin/env python3
"""confirm.py - User confirmation workflow for execution plans.

Implements the plan presentation and iterative confirmation loop:
1. Present plan summary (skill sequence, parameters, expected outputs)
2. Ask user for confirmation
3. If confirmed → proceed to execution
4. If rejected with feedback → regenerate plan, loop (max 5 iterations)
5. If max iterations reached → export Recipe YAML, terminate

Requirements addressed:
- 4.3: Present plan summary and wait for user confirmation
- 4.4: Allow up to 5 rounds of modification iteration
- 4.8: Terminate and export Recipe YAML after 5 rounds without confirmation
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

import yaml

# Maximum number of modification iterations before auto-termination
MAX_ITERATIONS = 5

# User response constants
CONFIRM_YES = "yes"
CONFIRM_CANCEL = "cancel"


@dataclass
class ConfirmationResult:
    """Result of the user confirmation workflow.

    Attributes:
        confirmed: Whether the user confirmed the plan.
        plan: The final execution plan (confirmed or last version before termination).
        exported_yaml_path: Path to exported Recipe YAML (when max iterations reached).
        iterations_used: Number of modification iterations consumed.
        reason: Why the workflow ended — "confirmed", "max_iterations", or "user_cancelled".
    """

    confirmed: bool
    plan: Optional[Dict[str, Any]] = None
    exported_yaml_path: Optional[str] = None
    iterations_used: int = 0
    reason: Optional[str] = None


def format_plan_summary(plan: Dict[str, Any]) -> str:
    """Format an execution plan as a human-readable summary.

    Shows:
    - Plan name
    - Skill execution sequence with step numbers
    - Key parameters for each skill
    - Expected output artifacts

    Args:
        plan: Execution plan dict with "name" and "steps" fields.

    Returns:
        Multi-line string suitable for display to the user.
    """
    lines: List[str] = []
    name = plan.get("name", "(unnamed)")
    steps = plan.get("steps", [])

    lines.append(f"{'=' * 50}")
    lines.append(f"  执行计划: {name}")
    lines.append(f"  共 {len(steps)} 个步骤")
    lines.append(f"{'=' * 50}")
    lines.append("")

    for i, step in enumerate(steps, start=1):
        skill = step.get("skill") or step.get("type") or step.get("name") or step.get("step", "unknown")
        params = step.get("params", {})
        artifacts = step.get("output_artifacts", [])
        timeout = step.get("timeout_s", 300)

        lines.append(f"  步骤 {i}: [{skill}]")

        # Format parameters — show key=value pairs
        if params:
            param_strs = []
            for key, value in params.items():
                param_strs.append(f"    {key}: {value}")
            lines.append("    参数:")
            lines.extend(param_strs)
        else:
            lines.append("    参数: (默认)")

        # Format expected outputs
        if artifacts:
            lines.append(f"    预期输出: {', '.join(artifacts)}")
        else:
            lines.append("    预期输出: (按契约定义)")

        if timeout != 300:
            lines.append(f"    超时: {timeout}s")

        lines.append("")

    lines.append(f"{'=' * 50}")
    return "\n".join(lines)


def _format_confirmation_prompt() -> str:
    """Generate the confirmation prompt text shown to the user."""
    return "确认执行? (yes/no/修改意见): "


def confirm_plan(
    plan: Dict[str, Any],
    get_user_response: Callable[[str], str],
    regenerate_plan: Callable[[str, Dict[str, Any]], Dict[str, Any]],
    run_dir: str,
) -> ConfirmationResult:
    """Run the user confirmation workflow for an execution plan.

    States: Generate Plan → Present User → Wait Confirm → Execute (or loop)

    The workflow presents the plan summary, asks the user for confirmation,
    and either proceeds or regenerates the plan based on feedback. After
    MAX_ITERATIONS (5) rounds without confirmation, it terminates and exports
    the current plan as Recipe YAML for manual editing.

    Args:
        plan: The initial execution plan dict (must contain "name" and "steps").
        get_user_response: Callback to get user input.
            Receives prompt string, returns user response string.
        regenerate_plan: Callback to regenerate the plan with user feedback.
            Receives (feedback_text, current_plan) and returns a new plan dict.
        run_dir: Directory for exporting Recipe YAML on max iterations.

    Returns:
        ConfirmationResult with confirmation status and final plan.
    """
    current_plan = plan
    iterations_used = 0

    for iteration in range(MAX_ITERATIONS):
        iterations_used = iteration + 1

        # Present plan summary to user (Req 4.3)
        summary = format_plan_summary(current_plan)
        prompt = f"{summary}\n{_format_confirmation_prompt()}"

        # Get user response
        response = get_user_response(prompt)
        response_stripped = response.strip().lower()

        # Check for confirmation
        if response_stripped == CONFIRM_YES:
            return ConfirmationResult(
                confirmed=True,
                plan=current_plan,
                exported_yaml_path=None,
                iterations_used=iterations_used,
                reason="confirmed",
            )

        # Check for explicit cancellation
        if response_stripped == CONFIRM_CANCEL:
            return ConfirmationResult(
                confirmed=False,
                plan=current_plan,
                exported_yaml_path=None,
                iterations_used=iterations_used,
                reason="user_cancelled",
            )

        # User provided modification feedback — regenerate plan (Req 4.4)
        feedback = response.strip()
        current_plan = regenerate_plan(feedback, current_plan)

    # Max iterations reached without confirmation (Req 4.8)
    # Export current plan as Recipe YAML for manual editing
    yaml_path = export_recipe_yaml(current_plan, run_dir)

    return ConfirmationResult(
        confirmed=False,
        plan=current_plan,
        exported_yaml_path=yaml_path,
        iterations_used=iterations_used,
        reason="max_iterations",
    )


def _plan_to_recipe_dict(plan: Dict[str, Any]) -> Dict[str, Any]:
    """Convert an Execution Plan to Recipe YAML dict format.

    Maps execution plan steps to the inline-map recipe format compatible
    with parse_recipe. The recipe format uses top-level keys per skill:
    recipe, geometry, mesh, solve, verify etc.

    Args:
        plan: Execution plan with "name" and "steps" fields.

    Returns:
        Dict suitable for YAML serialization in recipe format.
    """
    recipe: Dict[str, Any] = {}
    recipe["recipe"] = plan.get("name", "unnamed")

    for step in plan.get("steps", []):
        skill = step.get("skill", "")
        params = step.get("params", {})

        if skill == "geo":
            # Map geo params to geometry section
            recipe["geometry"] = dict(params)
        elif skill == "mesh":
            # Extract mesh-specific params (exclude paths to upstream artifacts)
            mesh_params = {
                k: v
                for k, v in params.items()
                if k not in ("brep_path",)
            }
            recipe["mesh"] = mesh_params
        elif skill == "material":
            recipe["material"] = dict(params) if params else {}
        elif skill == "discretize":
            # Discretize params not typically in recipe; include if present
            disc_params = {
                k: v
                for k, v in params.items()
                if k not in ("mesh_path", "material_path", "matrices_path")
            }
            if disc_params:
                recipe["discretize"] = disc_params
        elif skill == "solve":
            # Solve params: n_modes, c
            solve_params = {
                k: v
                for k, v in params.items()
                if k not in ("matrices_path", "ndof")
            }
            recipe["solve"] = solve_params
        elif skill == "post":
            # Post params not typically in recipe
            post_params = {
                k: v
                for k, v in params.items()
                if k not in ("modes_path", "mesh_path")
            }
            if post_params:
                recipe["post"] = post_params
        elif skill == "verify":
            # Verify params: benchmark, tol_pct
            verify_params = {
                k: v
                for k, v in params.items()
                if k not in ("post_summary_path",)
            }
            recipe["verify"] = verify_params

    return recipe


def export_recipe_yaml(plan: Dict[str, Any], output_dir: str) -> str:
    """Export an execution plan as Recipe YAML for manual editing.

    Produces an inline-map YAML subset format compatible with parse_recipe.
    The file is written to ``<output_dir>/recipe_exported.yaml``.

    Args:
        plan: Execution plan dict with "name" and "steps".
        output_dir: Directory to write the YAML file into.

    Returns:
        Absolute path to the exported YAML file.
    """
    os.makedirs(output_dir, exist_ok=True)

    recipe_dict = _plan_to_recipe_dict(plan)

    # Use YAML dump with default_flow_style for inline-map format per skill line
    yaml_content = yaml.dump(
        recipe_dict,
        default_flow_style=False,
        allow_unicode=True,
        sort_keys=False,
    )

    output_path = os.path.join(output_dir, "recipe_exported.yaml")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(yaml_content)

    return os.path.abspath(output_path)
