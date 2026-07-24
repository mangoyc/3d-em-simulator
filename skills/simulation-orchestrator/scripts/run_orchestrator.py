#!/usr/bin/env python3
"""run_orchestrator.py - Simulation Orchestrator skill entry point.

Integrates all orchestrator modules to provide two execution paths:

1. Recipe YAML direct execution (Req 10.1):
   Input is a .yaml/.yml file → skip NL/confirmation → parse → execute pipeline

2. Natural Language → Plan → Confirm → Execute (Req 4.5):
   Input is free text → LLM planning → user confirmation → execute pipeline

The orchestrator produces a summary report at work/<run_id>/orchestrator_report.txt
containing skill artifacts, resonant frequencies, Q factors, and verification status.

Requirements addressed: 4.5, 6.3, 6.4, 10.1
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

# Add scripts directory to sys.path for peer imports
_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

# Add project root for skills._common imports
_PROJECT_ROOT = str(Path(__file__).resolve().parents[3])
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from router import classify_input, InputType
from recipe_parser import parse_recipe, recipe_to_skill_params
from planner import generate_execution_plan, LLMClient
from confirm import confirm_plan, format_plan_summary
from executor import SkillStep, execute_pipeline
from llm_client import DeepSeekClient


# ---------------------------------------------------------------------------
# Report enrichment — extract results from run_dir outputs
# ---------------------------------------------------------------------------


def _read_json_safe(path: str) -> dict:
    """Read a JSON file safely, returning empty dict on any error."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


def _enrich_report(run_dir: str, base_report: str) -> str:
    """Enrich the orchestrator report with simulation results.

    Appends resonant frequency values, Q factors, and verification status
    extracted from skill output files in the run directory.

    Args:
        run_dir: The run directory containing skill outputs.
        base_report: The base report from execute_pipeline.

    Returns:
        Enriched report string with additional simulation result details.
    """
    lines = [base_report.rstrip()]
    lines.append("")
    lines.append("--- Simulation Results ---")

    # Extract mode data from modes.json (solve output)
    modes_path = os.path.join(run_dir, "modes.json")
    modes_data = _read_json_safe(modes_path)
    if modes_data:
        modes = modes_data.get("modes", [])
        if modes:
            lines.append("")
            lines.append("Resonant Frequencies:")
            for i, mode in enumerate(modes):
                freq = mode.get("frequency_hz", mode.get("frequency", "N/A"))
                q_factor = mode.get("q_factor", "N/A")
                mode_label = mode.get("label", f"Mode {i + 1}")
                lines.append(f"  {mode_label}: {freq} Hz (Q = {q_factor})")

    # Extract post-processing summary
    post_summary_path = os.path.join(run_dir, "post_summary.json")
    post_data = _read_json_safe(post_summary_path)
    if post_data:
        lines.append("")
        lines.append("Post-Processing Summary:")
        for key, value in post_data.items():
            if key not in ("artifacts", "status"):
                lines.append(f"  {key}: {value}")

    # Extract verification results
    verify_report_path = os.path.join(run_dir, "verify_report.json")
    verify_data = _read_json_safe(verify_report_path)
    if verify_data:
        lines.append("")
        lines.append("Verification:")
        passed = verify_data.get(
            "gate_pass",
            verify_data.get("passed", verify_data.get("result", "unknown")),
        )
        lines.append(f"  Status: {'PASS' if passed is True else 'FAIL' if passed is False else passed}")
        if "relative_error" in verify_data:
            lines.append(f"  Relative Error: {verify_data['relative_error']}")
        if "reference_freq" in verify_data:
            lines.append(f"  Reference Frequency: {verify_data['reference_freq']} Hz")
        if "computed_freq" in verify_data:
            lines.append(f"  Computed Frequency: {verify_data['computed_freq']} Hz")
        if "tolerance_pct" in verify_data:
            lines.append(f"  Tolerance: {verify_data['tolerance_pct']}%")

    lines.append("")
    lines.append("=== End of Report ===")
    lines.append("")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Recipe YAML execution path (Req 10.1)
# ---------------------------------------------------------------------------


def _run_recipe_path(yaml_path: str) -> int:
    """Execute a Recipe YAML file directly.

    Skips NL interpretation and user confirmation per Req 10.1.
    Parses the YAML, maps to skill parameters, and executes the pipeline.

    Args:
        yaml_path: Path to the recipe .yaml/.yml file.

    Returns:
        Exit code: 0 on success, 1 on failure.
    """
    # Parse recipe file
    try:
        config = parse_recipe(yaml_path)
    except FileNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except ValueError as e:
        print(f"Recipe validation error: {e}", file=sys.stderr)
        return 1

    # Determine run directory (Req 6.4)
    run_dir = os.path.join("work", config.name)

    # Map recipe config to skill parameters
    steps_data = recipe_to_skill_params(config, run_dir)

    # Per-step resilience policy declared in recipe YAML. A recipe without a
    # top-level "resilience" key stays fail-fast for backward compatibility.
    import yaml as _yaml
    try:
        with open(yaml_path, "r", encoding="utf-8") as _fh:
            _raw = _yaml.safe_load(_fh) or {}
    except Exception:
        _raw = {}
    _resilience = bool(_raw.get("resilience", False))
    _raw_steps = _raw.get("steps", []) or []

    # Convert to SkillStep objects (carry severity/retry/on_failure/fallback)
    skill_steps = []
    for _i, s in enumerate(steps_data):
        _rs = _raw_steps[_i] if _i < len(_raw_steps) else {}
        skill_steps.append(SkillStep(
            skill=s["skill"],
            params=s["params"],
            severity=_rs.get("severity", "critical"),
            retry=int(_rs.get("retry", 0) or 0),
            on_failure=_rs.get("on_failure", "stop"),
            fallback_backend=_rs.get("fallback_backend"),
        ))

    # Execute pipeline (Req 6.3). Quality probing is always on.
    success, statuses, report = execute_pipeline(
        skill_steps, run_dir, run_id=config.name, resilient=_resilience
    )

    # Enrich report with simulation results
    enriched_report = _enrich_report(run_dir, report)

    # Fold the verification gate into the overall status. The pipeline can
    # "complete" (every skill ran) while the physics gate fails, so we must
    # reflect that in the top-level status and exit code.
    verify_data = _read_json_safe(os.path.join(run_dir, "verify_report.json"))
    if verify_data and verify_data.get("gate_pass") is False:
        success = False
        enriched_report = enriched_report.replace(
            "Status: SUCCESS", "Status: FAILED (verification gate)"
        )
        if "Status: SUCCESS" not in enriched_report:
            # Header uses a different wording — prepend an explicit banner.
            enriched_report = (
                "=== Simulation FAILED: verification gate not passed ===\n\n"
                + enriched_report
            )

    # Overwrite report file with enriched version
    report_path = os.path.join(run_dir, "orchestrator_report.txt")
    try:
        from skills._common.io import write_atomic
        write_atomic(report_path, enriched_report)
    except ImportError:
        # Fallback: direct write
        os.makedirs(run_dir, exist_ok=True)
        with open(report_path, "w", encoding="utf-8") as f:
            f.write(enriched_report)

    return 0 if success else 1


# ---------------------------------------------------------------------------
# Natural language execution path (Req 4.5)
# ---------------------------------------------------------------------------


def _run_nl_path(user_input: str, run_dir: str) -> int:
    """Execute via natural language → plan → confirm → execute flow.

    Steps:
    1. Call DeepSeek LLM to generate execution plan
    2. Present plan to user for confirmation
    3. Execute confirmed plan

    Args:
        user_input: Natural language simulation description.
        run_dir: Base run directory.

    Returns:
        Exit code: 0 on success, 1 on failure.
    """
    print()
    print("=" * 55)
    print("  3D 腔体电磁仿真编排器")
    print("  DeepSeek AI 驱动仿真方案生成")
    print("=" * 55)
    print()
    print(f"  用户需求: {user_input}")
    print()
    print("  正在调用 DeepSeek 生成仿真方案...")
    print()

    # Step 1: Call DeepSeek to generate plan
    try:
        llm = DeepSeekClient(timeout_s=30.0)
        plan_dict = llm.generate_plan(user_input)
    except ConnectionError as e:
        print(f"  ✗ LLM 服务不可用: {e}", file=sys.stderr)
        print("  请提供 Recipe YAML 文件直接执行。")
        return 1
    except TimeoutError as e:
        print(f"  ✗ LLM 超时: {e}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"  ✗ 计划生成失败: {e}", file=sys.stderr)
        return 1

    if not plan_dict or "steps" not in plan_dict:
        print("  ✗ DeepSeek 返回了无效的执行计划。", file=sys.stderr)
        return 1

    print("  ✓ 仿真方案生成完成！")
    print()

    # Step 2: Confirm plan with user (Req 4.3, 4.4, 4.8)
    effective_run_dir = os.path.join("work", plan_dict.get("name", "unnamed"))

    def _get_user_response(prompt: str) -> str:
        """Get user response from stdin."""
        print(prompt, end="", flush=True)
        try:
            return input()
        except (EOFError, KeyboardInterrupt):
            return "cancel"

    def _regenerate_plan(feedback: str, current_plan: dict) -> dict:
        """Regenerate plan using DeepSeek with user feedback."""
        try:
            return llm.refine_plan(feedback, current_plan)
        except Exception:
            return current_plan

    confirm_result = confirm_plan(
        plan=plan_dict,
        get_user_response=_get_user_response,
        regenerate_plan=_regenerate_plan,
        run_dir=effective_run_dir,
    )

    # Handle unconfirmed plans
    if not confirm_result.confirmed:
        if confirm_result.reason == "max_iterations":
            print(
                f"\n  计划在 {confirm_result.iterations_used} 轮后仍未确认。"
                f"\n  已导出 Recipe YAML: {confirm_result.exported_yaml_path}"
            )
            print("  请手动编辑 YAML 文件后直接执行。")
        elif confirm_result.reason == "user_cancelled":
            print("\n  用户取消了计划执行。")
        else:
            print(f"\n  计划未确认: {confirm_result.reason}")
        return 1

    # Step 3: Execute confirmed plan (Req 4.5, 6.3)
    confirmed_plan = confirm_result.plan
    confirmed_run_dir = os.path.join("work", confirmed_plan.get("name", "unnamed"))

    _resilience = bool(confirmed_plan.get("resilience", True))
    skill_steps = [
        SkillStep(
            skill=s.get("skill") or s.get("name") or s.get("type") or s.get("step", "unknown"),
            params=s.get("params", {}),
            severity=s.get("severity", "critical"),
            retry=int(s.get("retry", 0) or 0),
            on_failure=s.get("on_failure", "stop"),
            fallback_backend=s.get("fallback_backend"),
        )
        for s in confirmed_plan.get("steps", [])
    ]

    print()
    print("  开始执行仿真流水线...")
    print()

    success, statuses, report = execute_pipeline(
        skill_steps,
        confirmed_run_dir,
        run_id=confirmed_plan.get("name", "unnamed"),
        resilient=_resilience,
    )

    # Enrich report with simulation results
    enriched_report = _enrich_report(confirmed_run_dir, report)

    # Overwrite report with enriched version
    report_path = os.path.join(confirmed_run_dir, "orchestrator_report.txt")
    try:
        from skills._common.io import write_atomic
        write_atomic(report_path, enriched_report)
    except ImportError:
        os.makedirs(confirmed_run_dir, exist_ok=True)
        with open(report_path, "w", encoding="utf-8") as f:
            f.write(enriched_report)

    return 0 if success else 1


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------


def main() -> int:
    """Orchestrator main entry point.

    Usage:
        python run_orchestrator.py <input> [run_dir]

    Arguments:
        input: Either a path to a .yaml/.yml recipe file, or a natural
               language simulation description string.
        run_dir: Optional override for the run directory.
                 Defaults to work/<recipe_name> or work/default.

    Returns:
        Exit code: 0 on success, 1 on failure.
    """
    if len(sys.argv) < 2:
        print(
            "用法: python run_orchestrator.py <input> [run_dir]\n"
            "\n"
            "  input    Recipe YAML 文件路径 (.yaml/.yml) 或自然语言仿真描述\n"
            "  run_dir  (可选) 运行目录，默认 work/<name>\n",
            file=sys.stderr,
        )
        return 1

    input_str = sys.argv[1]
    run_dir = sys.argv[2] if len(sys.argv) > 2 else "work/default"

    # Route input (Req 10.1, 10.2)
    input_type = classify_input(input_str)

    if input_type == InputType.RECIPE_FILE:
        # Recipe YAML direct execution — skip NL and confirmation
        return _run_recipe_path(input_str)
    else:
        # Natural language path — LLM planning with user confirmation
        return _run_nl_path(input_str, run_dir)


if __name__ == "__main__":
    sys.exit(main())
