#!/usr/bin/env python3
"""executor.py - Fail-fast skill pipeline execution engine.

Executes a sequence of skills in order, passing a shared run_dir for
inter-skill file-based communication. Implements fail-fast semantics:
if any skill fails (error or timeout), no subsequent skills are executed.

Requirements addressed:
- 6.1: State transition output (pending → running → completed/failed)
- 6.2: Fail-fast — stop pipeline on first failure, produce failure report
- 6.3: Generate orchestrator report (success summary or failure details)
- 6.4: Write outputs to work/<run_id>/ directory
- 6.5: 300-second per-skill timeout with process termination
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import List, Optional, Tuple

# Add project root to path for skills._common imports
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from skills._common.io import write_atomic


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------


class SkillState(Enum):
    """Lifecycle states for a skill execution step."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class SkillStep:
    """A single step in the execution pipeline.

    Attributes:
        skill: Skill name (geo, mesh, material, discretize, solve, post, verify).
        params: JSON-serializable parameters for the skill.
        timeout_s: Per-skill timeout in seconds (default 300).
        severity: "critical" (downstream depends on it) or "optional".
        retry: Number of automatic retries on failure (resilient mode only).
        on_failure: Policy on failure — "stop" (default), "retry", "skip",
            "degrade", "fallback".
        fallback_backend: Alternate backend name for the "fallback" policy.
    """

    skill: str
    params: dict
    timeout_s: float = 300.0
    severity: str = "critical"
    retry: int = 0
    on_failure: str = "stop"
    fallback_backend: Optional[str] = None


@dataclass
class SkillStatus:
    """Execution status for a completed or failed skill step.

    Attributes:
        skill: Skill name.
        state: Final state after execution.
        artifacts: List of output artifact relative paths.
        error: Error message if failed.
        elapsed_s: Wall-clock execution time in seconds.
        quality: Per-skill quality assessment from quality_probe (or None).
        degraded: True when the step completed via a resilience policy
            (retry/skip/degrade/fallback) rather than cleanly.
    """

    skill: str
    state: SkillState
    artifacts: List[str] = field(default_factory=list)
    error: Optional[str] = None
    elapsed_s: float = 0.0
    quality: Optional[dict] = None
    degraded: bool = False


# ---------------------------------------------------------------------------
# State transition logging (Req 6.1)
# ---------------------------------------------------------------------------


def _log_transition(skill: str, old_state: SkillState, new_state: SkillState) -> None:
    """Print a timestamped state transition line to stdout.

    Format: [<timestamp>] <skill>: <old_state> → <new_state>
    """
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{timestamp}] {skill}: {old_state.value} → {new_state.value}")


# ---------------------------------------------------------------------------
# Report generation (Req 6.3)
# ---------------------------------------------------------------------------


def _generate_report(
    run_id: str,
    success: bool,
    statuses: List[SkillStatus],
) -> str:
    """Generate the orchestrator report text.

    Args:
        run_id: Identifier for this run.
        success: Whether all skills completed successfully.
        statuses: Ordered list of skill execution statuses.

    Returns:
        Multi-line report string.
    """
    lines: List[str] = []
    lines.append("=== Orchestrator Report ===")
    lines.append(f"Run: {run_id}")
    lines.append(f"Status: {'SUCCESS' if success else 'FAILED'}")
    lines.append("")
    lines.append("--- Skill Results ---")

    for st in statuses:
        artifacts_str = ", ".join(st.artifacts) if st.artifacts else "(none)"
        q_str = ""
        if st.quality is not None:
            q = st.quality
            q_str = f"  quality={q['status']}(score={q['score']:.2f})"
        deg = " [DEGRADED]" if st.degraded else ""
        lines.append(
            f"[{st.skill}] {st.state.value}{deg} ({st.elapsed_s:.1f}s){q_str} → {artifacts_str}"
        )

    # Failure details section
    failed_skills = [s for s in statuses if s.state == SkillState.FAILED]
    if failed_skills:
        lines.append("")
        lines.append("--- Failure Details ---")
        for fs in failed_skills:
            lines.append(f"Skill: {fs.skill}")
            lines.append(f"Error: {fs.error or '(unknown)'}")
            if fs.artifacts:
                lines.append(f"Artifacts: {', '.join(fs.artifacts)}")

    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Skill subprocess execution
# ---------------------------------------------------------------------------


def _resolve_skill_script(skill: str) -> str:
    """Resolve the path to a skill's run script.

    Looks for: skills/<skill>/scripts/run_<skill>.py relative to project root.
    Handles aliases (e.g. "visualize" -> "interactive-visualization/scripts/run_visualize.py").

    Returns:
        Absolute path to the skill script.

    Raises:
        FileNotFoundError: If the script does not exist.
    """
    project_root = Path(__file__).resolve().parents[3]

    # Skill name to directory/script mapping for non-standard names
    _SKILL_ALIASES = {
        "visualize": ("interactive-visualization", "run_visualize"),
    }

    if skill in _SKILL_ALIASES:
        dir_name, script_name = _SKILL_ALIASES[skill]
        script_path = project_root / "skills" / dir_name / "scripts" / f"{script_name}.py"
    else:
        script_path = project_root / "skills" / skill / "scripts" / f"run_{skill}.py"

    if not script_path.exists():
        raise FileNotFoundError(f"Skill script not found: {script_path}")
    return str(script_path)


def _write_skill_input(run_dir: str, skill: str, params: dict) -> str:
    """Write the skill's input JSON to the run directory.

    Automatically injects upstream artifact paths that skills expect
    but may not be explicitly set in the plan params (auto-wiring).

    Args:
        run_dir: The shared run directory.
        skill: Skill name.
        params: Parameters dict to serialize.

    Returns:
        Path to the written input JSON file.
    """
    # Auto-inject upstream artifact paths based on skill dependencies
    enriched = dict(params)
    _inject_upstream_artifacts(run_dir, skill, enriched)

    input_path = os.path.join(run_dir, f"input_{skill}.json")
    content = json.dumps(enriched, indent=2, ensure_ascii=False)
    write_atomic(input_path, content)
    return input_path


def _inject_upstream_artifacts(run_dir: str, skill: str, params: dict) -> None:
    """Inject upstream artifact paths that the skill needs.

    Paths are relative to run_dir since subprocess cwd is set to run_dir.

    Args:
        run_dir: The shared run directory.
        skill: Current skill name.
        params: Params dict to augment in-place.
    """
    abs_run_dir = os.path.abspath(run_dir)

    if skill == "mesh":
        if "brep_path" not in params:
            params["brep_path"] = "geometry.brep"
        # Pass geometry dimensions from geo input if available
        geo_input = os.path.join(abs_run_dir, "input_geo.json")
        if os.path.exists(geo_input):
            try:
                with open(geo_input, "r", encoding="utf-8") as f:
                    geo_params = json.load(f)
                for key in ("w", "h", "d", "r", "type"):
                    if key in geo_params and f"geo_{key}" not in params:
                        params[f"geo_{key}"] = geo_params[key]
            except (json.JSONDecodeError, OSError):
                pass

    elif skill == "discretize":
        if "msh_path" not in params:
            params["msh_path"] = "mesh.msh"
        if "material_path" not in params:
            params["material_path"] = "material.json"

    elif skill == "solve":
        if "matrices_path" not in params:
            params["matrices_path"] = "matrices.npz"
        # Read ndof from discretize_meta.json if available
        if "ndof" not in params:
            meta_path = os.path.join(abs_run_dir, "discretize_meta.json")
            if os.path.exists(meta_path):
                try:
                    with open(meta_path, "r", encoding="utf-8") as f:
                        meta = json.load(f)
                    params["ndof"] = meta.get("ndof", 0)
                except (json.JSONDecodeError, OSError):
                    params["ndof"] = 0

    elif skill == "post":
        if "modes_path" not in params:
            params["modes_path"] = "modes.json"
        if "msh_path" not in params:
            params["msh_path"] = "mesh.msh"
        if "matrices_path" not in params:
            params["matrices_path"] = "matrices.npz"
        if "material_path" not in params:
            params["material_path"] = "material.json"
        # Read ndof from discretize_meta.json if available
        if "ndof" not in params:
            meta_path = os.path.join(abs_run_dir, "discretize_meta.json")
            if os.path.exists(meta_path):
                try:
                    with open(meta_path, "r", encoding="utf-8") as f:
                        meta = json.load(f)
                    params["ndof"] = meta.get("ndof", 0)
                except (json.JSONDecodeError, OSError):
                    params["ndof"] = 0

    elif skill == "verify":
        if "post_summary_path" not in params:
            params["post_summary_path"] = "post_summary.json"

    elif skill == "visualize":
        # Handled entirely by _execute_visualize_all_tiers, no inject needed
        if "run_dir" not in params:
            params["run_dir"] = run_dir


def _read_skill_status(run_dir: str, skill: str) -> Optional[dict]:
    """Read the skill's status JSON from the run directory.

    Returns:
        Parsed status dict, or None if the file doesn't exist.
    """
    # Standard naming: <skill>_status.json
    status_path = os.path.join(run_dir, f"{skill}_status.json")
    if os.path.exists(status_path):
        with open(status_path, "r", encoding="utf-8") as f:
            return json.load(f)

    # Alternative naming for visualization skill: viz_status.json
    if skill == "visualize":
        alt_path = os.path.join(run_dir, "viz_status.json")
        if os.path.exists(alt_path):
            with open(alt_path, "r", encoding="utf-8") as f:
                return json.load(f)

    return None


def _execute_visualize_all_tiers(
    step: SkillStep,
    run_dir: str,
    python_exe: str,
) -> SkillStatus:
    """Execute all 3 visualization tiers sequentially.

    Tier 1: Plotly HTML preview (always)
    Tier 2: PyVista slice + isosurface (if available, generates PNGs)
    Tier 3: trame server start (if available)

    Non-critical tiers (2 & 3) failing does not cause overall failure.
    """
    start_time = time.perf_counter()
    all_artifacts = []
    viz_run_dir = step.params.get("run_dir", run_dir)

    try:
        script_path = _resolve_skill_script("visualize")
    except FileNotFoundError as e:
        return SkillStatus(
            skill="visualize", state=SkillState.FAILED,
            error=str(e), elapsed_s=0.0,
        )

    # Setup environment
    env = os.environ.copy()
    project_root = str(Path(__file__).resolve().parents[3])
    existing_pypath = env.get("PYTHONPATH", "")
    paths_to_add = [project_root]
    build_python = os.path.join(project_root, "build", "python")
    if os.path.isdir(build_python):
        paths_to_add.append(build_python)
    env["PYTHONPATH"] = os.pathsep.join(paths_to_add + ([existing_pypath] if existing_pypath else []))
    env["PYVISTA_OFF_SCREEN"] = "true"  # For PyVista PNG generation

    # --- Tier 1: Plotly HTML preview ---
    tier1_params = {"run_dir": viz_run_dir, "backend": "plotly", "operation": "preview"}
    tier1_input = _write_skill_input(run_dir, "visualize_t1", tier1_params)
    try:
        r = subprocess.run(
            [python_exe, script_path, tier1_input, viz_run_dir],
            timeout=60, capture_output=True, text=True, env=env,
        )
        if r.returncode == 0:
            all_artifacts.append("visualization.html")
    except Exception:
        pass

    # --- Tier 2: PyVista slice + isosurface (non-critical) ---
    for op, fname in [("slice", "slice.png"), ("isosurface", "isosurface_E_magnitude.png")]:
        tier2_params = {
            "run_dir": viz_run_dir, "backend": "pyvista", "operation": op,
            "params": {"field": "E_magnitude"},
        }
        if op == "slice":
            tier2_params["params"]["normal"] = [0, 0, 1]
        elif op == "isosurface":
            tier2_params["params"]["values"] = 5
        tier2_input = _write_skill_input(run_dir, f"visualize_{op}", tier2_params)
        try:
            r = subprocess.run(
                [python_exe, script_path, tier2_input, viz_run_dir],
                timeout=60, capture_output=True, text=True, env=env,
            )
            if r.returncode == 0 and os.path.exists(os.path.join(viz_run_dir, fname)):
                all_artifacts.append(fname)
        except Exception:
            pass  # PyVista tier is non-critical

    # --- Tier 3: trame server (start as background process) ---
    tier3_params = {
        "run_dir": viz_run_dir, "backend": "trame", "operation": "start_server",
        "params": {"port": 8080},
    }
    tier3_input = _write_skill_input(run_dir, "visualize_trame", tier3_params)
    try:
        r = subprocess.run(
            [python_exe, script_path, tier3_input, viz_run_dir],
            timeout=15, capture_output=True, text=True, env=env,
        )
        if r.returncode == 0:
            # Read viz_status to get server URL
            trame_status_path = os.path.join(viz_run_dir, "viz_status.json")
            if os.path.exists(trame_status_path):
                with open(trame_status_path, "r", encoding="utf-8") as f:
                    trame_status = json.load(f)
                server_url = trame_status.get("server_url", "")
                if server_url:
                    all_artifacts.append(f"trame: {server_url}")
    except subprocess.TimeoutExpired:
        # trame may block if it starts successfully (expected)
        all_artifacts.append("trame: http://localhost:8080 (starting)")
    except Exception:
        pass  # trame tier is non-critical

    elapsed = time.perf_counter() - start_time

    # Check if at least Tier 1 succeeded
    if "visualization.html" in all_artifacts:
        # Write a combined viz_status.json
        combined_status = {
            "result": "success",
            "artifacts": all_artifacts,
            "elapsed_s": round(elapsed, 3),
        }
        status_path = os.path.join(viz_run_dir, "viz_status.json")
        write_atomic(status_path, json.dumps(combined_status, indent=2, ensure_ascii=False))

        return SkillStatus(
            skill="visualize", state=SkillState.COMPLETED,
            artifacts=all_artifacts, elapsed_s=elapsed,
        )
    else:
        return SkillStatus(
            skill="visualize", state=SkillState.FAILED,
            error="Plotly preview generation failed",
            elapsed_s=elapsed,
        )


def _execute_skill(
    step: SkillStep,
    run_dir: str,
    python_executable: Optional[str] = None,
) -> SkillStatus:
    """Execute a single skill as a subprocess with timeout.

    Args:
        step: The skill step to execute.
        run_dir: Shared run directory for all I/O.
        python_executable: Python interpreter path (defaults to sys.executable).

    Returns:
        SkillStatus reflecting execution outcome.
    """
    python_exe = python_executable or sys.executable
    skill = step.skill

    # Special handling for visualize skill: always run all 3 tiers
    if skill == "visualize":
        return _execute_visualize_all_tiers(step, run_dir, python_exe)

    # Write input JSON
    input_path = _write_skill_input(run_dir, skill, step.params)

    # Resolve script path
    try:
        script_path = _resolve_skill_script(skill)
    except FileNotFoundError as e:
        return SkillStatus(
            skill=skill,
            state=SkillState.FAILED,
            error=str(e),
            elapsed_s=0.0,
        )

    # Execute as subprocess with timeout (Req 6.5)
    start_time = time.perf_counter()
    # Ensure PYTHONPATH includes project root and build/python for C++ bindings
    env = os.environ.copy()
    project_root = str(Path(__file__).resolve().parents[3])
    existing_pypath = env.get("PYTHONPATH", "")
    paths_to_add = [project_root]
    build_python = os.path.join(project_root, "build", "python")
    if os.path.isdir(build_python):
        paths_to_add.append(build_python)
    env["PYTHONPATH"] = os.pathsep.join(paths_to_add + ([existing_pypath] if existing_pypath else []))

    try:
        result = subprocess.run(
            [python_exe, script_path, input_path, run_dir],
            timeout=step.timeout_s,
            capture_output=True,
            text=True,
            env=env,
        )
        elapsed = time.perf_counter() - start_time
    except subprocess.TimeoutExpired:
        elapsed = time.perf_counter() - start_time
        return SkillStatus(
            skill=skill,
            state=SkillState.FAILED,
            error=f"Skill '{skill}' exceeded timeout of {step.timeout_s:.0f}s",
            elapsed_s=elapsed,
        )
    except OSError as e:
        elapsed = time.perf_counter() - start_time
        return SkillStatus(
            skill=skill,
            state=SkillState.FAILED,
            error=f"Failed to start skill process: {e}",
            elapsed_s=elapsed,
        )

    # Read the skill's status JSON output
    status_data = _read_skill_status(run_dir, skill)

    if status_data is not None:
        skill_result = status_data.get("result", "failed")
        artifacts = status_data.get("artifacts", [])
        error = status_data.get("error")
        status_elapsed = status_data.get("elapsed_s", elapsed)

        if skill_result == "success":
            return SkillStatus(
                skill=skill,
                state=SkillState.COMPLETED,
                artifacts=artifacts,
                elapsed_s=status_elapsed,
            )
        else:
            return SkillStatus(
                skill=skill,
                state=SkillState.FAILED,
                artifacts=artifacts,
                error=error or f"Skill '{skill}' reported failure",
                elapsed_s=status_elapsed,
            )
    else:
        # No status file produced — treat as failure
        stderr_msg = result.stderr.strip() if result.stderr else ""
        error_msg = (
            f"Skill '{skill}' did not produce status JSON "
            f"(exit code: {result.returncode})"
        )
        if stderr_msg:
            error_msg += f": {stderr_msg[:512]}"

        return SkillStatus(
            skill=skill,
            state=SkillState.FAILED,
            error=error_msg,
            elapsed_s=elapsed,
        )


# ---------------------------------------------------------------------------
# Pipeline execution (Req 6.2) + quality probing + fault tolerance
# ---------------------------------------------------------------------------


def _handle_failure(
    step: SkillStep,
    status: SkillStatus,
    run_dir: str,
    python_exe: Optional[str],
    resilient: bool,
) -> str:
    """Apply the step's on_failure policy. Returns 'continued' or 'stop'.

    Policies (only active when ``resilient=True``):
      - retry     : re-run the skill up to ``step.retry`` times (exponential backoff)
      - skip       : mark completed-but-degraded, continue (downstream may still fail)
      - degrade    : same as skip, but semantically "degraded output acceptable"
      - fallback   : re-run with ``fallback_backend`` if set, else degrade
      - stop       : stop the pipeline (fail-fast; default / backward-compatible)
    """
    action = step.on_failure if resilient else "stop"

    if action == "retry" and step.retry > 0:
        for attempt in range(1, step.retry + 1):
            time.sleep(min(2 ** attempt, 30))
            print(f"  retry {attempt}/{step.retry} for '{step.skill}'")
            st = _execute_skill(step, run_dir, python_exe)
            if st.state == SkillState.COMPLETED:
                status.state = SkillState.COMPLETED
                status.error = None
                status.degraded = False
                status.artifacts = st.artifacts
                return "continued"
        # exhausted: fall through to degrade/stop

    if action in ("skip", "degrade", "fallback"):
        if action == "fallback" and step.fallback_backend:
            step.params = dict(step.params)
            step.params["backend"] = step.fallback_backend
            st = _execute_skill(step, run_dir, python_exe)
            if st.state == SkillState.COMPLETED:
                status.state = SkillState.COMPLETED
                status.degraded = True
                status.artifacts = st.artifacts
                status.error = (status.error or "") + " [auto-fallback]"
                return "continued"
        # degrade / skip / fallback-without-backend
        status.state = SkillState.COMPLETED
        status.degraded = True
        status.error = (status.error or "") + f" [auto-{action}d]"
        return "continued"

    return "stop"


def _write_quality_report(run_dir: str, statuses: List[SkillStatus]) -> None:
    """Aggregate per-skill quality probes into quality_report.json."""
    try:
        from quality_probe import run_quality_report
        run_quality_report(run_dir, [s.skill for s in statuses])
    except Exception:
        pass


def execute_pipeline(
    steps: List[SkillStep],
    run_dir: str,
    run_id: str = "unknown",
    python_executable: Optional[str] = None,
    resilient: bool = False,
    quality: bool = True,
) -> Tuple[bool, List[SkillStatus], str]:
    """Execute skills in order, with optional quality probing and fault tolerance.

    Args:
        steps: Ordered list of skill steps to execute.
        run_dir: Run directory for all skill I/O.
        run_id: Identifier for this pipeline run (used in report).
        python_executable: Python interpreter path (defaults to sys.executable).
        resilient: When True, a failing/unhealthy skill is handled per its
            ``on_failure`` policy (retry / skip / degrade / fallback) and the
            pipeline continues. When False, fail-fast is preserved (the
            historical default; existing callers are unaffected).
        quality: When True, run quality_probe on every completed skill and
            write <run_dir>/quality_report.json.

    Returns:
        Tuple of (success, statuses, report).
    """
    # Ensure run_dir exists
    Path(run_dir).mkdir(parents=True, exist_ok=True)

    statuses: List[SkillStatus] = []
    success = True

    for step in steps:
        skill = step.skill

        # Transition: pending → running (Req 6.1)
        _log_transition(skill, SkillState.PENDING, SkillState.RUNNING)

        # Execute the skill
        status = _execute_skill(step, run_dir, python_executable)
        statuses.append(status)

        # --- passive quality probe (read-only, never re-runs physics) ---
        if quality:
            try:
                from quality_probe import probe_skill
                status.quality = probe_skill(skill, run_dir)
            except Exception:
                status.quality = None

        # --- decide whether this step "failed" ---
        process_failed = status.state == SkillState.FAILED
        quality_failed = bool(
            status.quality
            and status.quality.get("status") == "failed"
            and step.on_failure != "stop"
        )
        if not (process_failed or quality_failed):
            _log_transition(skill, SkillState.RUNNING, SkillState.COMPLETED)
            continue

        # --- failure handling (retry / skip / degrade / fallback / stop) ---
        outcome = _handle_failure(step, status, run_dir, python_executable, resilient)
        if outcome == "continued":
            _log_transition(skill, SkillState.RUNNING, SkillState.COMPLETED)
            print(f"[{skill}] handled as '{step.on_failure}' — pipeline continues")
            continue

        # stop (fail-fast or exhausted retries)
        _log_transition(skill, SkillState.RUNNING, SkillState.FAILED)
        success = False
        break

    # Generate report (Req 6.3)
    report = _generate_report(run_id, success, statuses)

    # Write report to run_dir (Req 6.4)
    report_path = os.path.join(run_dir, "orchestrator_report.txt")
    write_atomic(report_path, report)

    # Also output to stdout
    print(report)

    # Quality report (independent of the text report)
    if quality:
        _write_quality_report(run_dir, statuses)

    return success, statuses, report
