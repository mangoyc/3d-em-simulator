#!/usr/bin/env python3
"""run_verify.py - Verify openclaw skill entry point.

Reads JSON input parameters, validates against the Verify Input Contract schema,
loads post_summary.json, invokes the C++ verify core via pybind11, and writes
verify_report.json + verify_status.json to the run directory.

Implements the TE₁₀₁ acceptance gate: relative error < 0.1% (configurable via tol_pct).

Requirements addressed: 1.1, 1.2, 1.5, 1.6, 2.5, 3.6, 11.1, 11.4
"""

import json
import sys
import time
from pathlib import Path

# Add project root to path for skills._common imports
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from skills._common.io import write_atomic, write_status
from skills._common.validation import load_and_validate, ContractValidationError

# ---------------------------------------------------------------------------
# Verify Input Contract JSON Schema (Inter_Skill_Contract)
# ---------------------------------------------------------------------------
VERIFY_INPUT_SCHEMA = {
    "type": "object",
    "required": ["post_summary_path", "benchmark"],
    "properties": {
        "post_summary_path": {"type": "string"},
        "benchmark": {
            "type": "object",
            "required": ["name", "mode", "a", "b", "d"],
            "properties": {
                "name": {"type": "string"},
                "mode": {"type": "string", "pattern": "^(TE|TM)\\d{3}$"},
                "a": {"type": "number", "exclusiveMinimum": 0},
                "b": {"type": "number", "exclusiveMinimum": 0},
                "d": {"type": "number", "exclusiveMinimum": 0},
                "c": {"type": "number", "default": 299792458.0},
            },
        },
        "tol_pct": {"type": "number", "minimum": 0, "default": 0.1},
    },
}

SKILL_NAME = "verify"


def main() -> int:
    """Entry point for the verify skill.

    Usage: python run_verify.py <input_json_path> <run_dir>

    Returns:
        0 on success, 1 on failure.
    """
    if len(sys.argv) < 3:
        print(
            f"Usage: {sys.argv[0]} <input_json_path> <run_dir>",
            file=sys.stderr,
        )
        return 1

    input_path = sys.argv[1]
    run_dir = sys.argv[2]

    # Ensure run_dir exists
    Path(run_dir).mkdir(parents=True, exist_ok=True)

    start_time = time.perf_counter()

    # ------------------------------------------------------------------
    # 1. Load and validate JSON input against schema
    # ------------------------------------------------------------------
    try:
        params = load_and_validate(input_path, VERIFY_INPUT_SCHEMA)
    except ContractValidationError as e:
        elapsed = time.perf_counter() - start_time
        write_status(run_dir, SKILL_NAME, "failed", elapsed_s=elapsed, error=str(e))
        return 1
    except (FileNotFoundError, Exception) as e:
        elapsed = time.perf_counter() - start_time
        write_status(run_dir, SKILL_NAME, "failed", elapsed_s=elapsed, error=str(e))
        return 1

    # ------------------------------------------------------------------
    # 2. Import cavity.verify and cavity.post (pybind11 bridge)
    #    Per Req 2.6: ImportError within 2 seconds if module unavailable
    # ------------------------------------------------------------------
    try:
        import cavity.post  # noqa: E402 - needed for PostResult/ModeReport types
        import cavity.verify  # noqa: E402
    except ImportError as e:
        elapsed = time.perf_counter() - start_time
        error_msg = f"Failed to import cavity modules: {e}"
        write_status(run_dir, SKILL_NAME, "failed", elapsed_s=elapsed, error=error_msg)
        return 1

    # ------------------------------------------------------------------
    # 3. Load post_summary.json → reconstruct PostResult
    # ------------------------------------------------------------------
    post_summary_path = params["post_summary_path"]
    # Resolve relative path against run_dir
    if not Path(post_summary_path).is_absolute():
        post_summary_path = str(Path(run_dir) / post_summary_path)
    try:
        with open(post_summary_path, "r", encoding="utf-8") as f:
            post_summary = json.load(f)
    except FileNotFoundError:
        elapsed = time.perf_counter() - start_time
        error_msg = f"Post summary file not found: {post_summary_path}"
        write_status(run_dir, SKILL_NAME, "failed", elapsed_s=elapsed, error=error_msg)
        return 1
    except (json.JSONDecodeError, Exception) as e:
        elapsed = time.perf_counter() - start_time
        error_msg = f"Failed to load post summary: {e}"
        write_status(run_dir, SKILL_NAME, "failed", elapsed_s=elapsed, error=error_msg)
        return 1

    # ------------------------------------------------------------------
    # 4. Build PostResult from summary (modes with frequency values)
    #    PostResult and ModeReport live in cavity.post module
    # ------------------------------------------------------------------
    try:
        post_result = cavity.post.PostResult()
        modes_data = post_summary.get("modes", [])
        modes_list = []
        for mode_data in modes_data:
            mode_report = cavity.post.ModeReport()
            mode_report.index = mode_data.get("index", 0)
            mode_report.f = mode_data.get("f", 0.0)
            mode_report.label = mode_data.get("label", "")
            modes_list.append(mode_report)
        post_result.modes = modes_list  # batch assign (pybind11 list copy semantics)
        post_result.ok = True
    except (AttributeError, TypeError, KeyError) as e:
        elapsed = time.perf_counter() - start_time
        error_msg = f"Failed to reconstruct PostResult: {e}"
        write_status(run_dir, SKILL_NAME, "failed", elapsed_s=elapsed, error=error_msg)
        return 1

    # ------------------------------------------------------------------
    # 5. Build BenchmarkSpec from params
    # ------------------------------------------------------------------
    benchmark_params = params["benchmark"]
    try:
        benchmark = cavity.verify.BenchmarkSpec()
        benchmark.name = benchmark_params["name"]
        benchmark.mode = benchmark_params["mode"]
        benchmark.a = benchmark_params["a"]
        benchmark.b = benchmark_params["b"]
        benchmark.d = benchmark_params["d"]
        benchmark.c = benchmark_params.get("c", 299792458.0)
    except (AttributeError, KeyError) as e:
        elapsed = time.perf_counter() - start_time
        error_msg = f"Failed to build BenchmarkSpec: {e}"
        write_status(run_dir, SKILL_NAME, "failed", elapsed_s=elapsed, error=error_msg)
        return 1

    # ------------------------------------------------------------------
    # 6. Build VerifyInput and call cavity.verify.verify()
    # ------------------------------------------------------------------
    tol_pct = params.get("tol_pct", 0.1)

    try:
        verify_input = cavity.verify.VerifyInput()
        verify_input.post = post_result
        verify_input.benchmark = benchmark
        verify_input.tol_pct = tol_pct

        result = cavity.verify.verify(verify_input, run_dir)
    except (ValueError, RuntimeError, IndexError) as e:
        # C++ exceptions mapped via pybind11 (Req 2.4)
        elapsed = time.perf_counter() - start_time
        write_status(
            run_dir, SKILL_NAME, "failed",
            elapsed_s=elapsed, error=str(e),
        )
        return 1
    except Exception as e:
        elapsed = time.perf_counter() - start_time
        write_status(
            run_dir, SKILL_NAME, "failed",
            elapsed_s=elapsed, error=f"Unexpected error: {e}",
        )
        return 1

    # ------------------------------------------------------------------
    # 7. Write verify_report.json
    # ------------------------------------------------------------------
    report = {
        "gate_pass": result.gate_pass,
        "benchmark": benchmark_params["name"],
        "tol_pct": tol_pct,
        "checks": [],
    }

    for check in result.checks:
        report["checks"].append({
            "mode": benchmark_params["mode"],
            "index": check.index,
            "f_computed": check.f_computed,
            "f_analytic": check.f_analytic,
            "error_pct": check.error_pct,
            "pass": check.pass_,
        })

    report_path = str(Path(run_dir) / "verify_report.json")
    report_json = json.dumps(report, indent=2, ensure_ascii=False)
    write_atomic(report_path, report_json)

    # ------------------------------------------------------------------
    # 8. Write verify_status.json via common helper
    # ------------------------------------------------------------------
    elapsed = time.perf_counter() - start_time

    if not result.ok:
        write_status(
            run_dir, SKILL_NAME, "failed",
            elapsed_s=elapsed, error=result.error,
        )
        return 1

    artifacts = ["verify_report.json"]
    write_status(
        run_dir, SKILL_NAME, "success",
        artifacts=artifacts, elapsed_s=elapsed,
    )

    # Print gate result for orchestrator visibility
    gate_status = "PASSED" if result.gate_pass else "FAILED"
    print(f"Verification gate: {gate_status} (tol={tol_pct}%)")
    for check in result.checks:
        check_status = "PASS" if check.pass_ else "FAIL"
        print(
            f"  Mode index={check.index}: "
            f"f_computed={check.f_computed:.6e} Hz, "
            f"f_analytic={check.f_analytic:.6e} Hz, "
            f"error={check.error_pct:.4f}% [{check_status}]"
        )

    return 0


if __name__ == "__main__":
    sys.exit(main())
