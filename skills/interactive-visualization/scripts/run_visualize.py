#!/usr/bin/env python3
"""run_visualize.py - Interactive Visualization openclaw skill entry point.

Accepts a Visualization_Command JSON and a run directory, validates inputs,
loads simulation data, routes to the appropriate backend, and writes
viz_status.json with execution results.

Requirements addressed: 1.5, 6.5, 8.5
"""

from __future__ import annotations

import json
import os
import sys
import time

# ---------------------------------------------------------------------------
# Dependency gate: plotly and numpy are REQUIRED.
# Must terminate within 2 seconds if missing (Requirement 8.5).
# ---------------------------------------------------------------------------
_MISSING_DEPS: list[str] = []
_DEP_CHECK_START = time.time()

try:
    import numpy  # noqa: F401
except ImportError:
    _MISSING_DEPS.append("numpy")

try:
    import plotly  # noqa: F401
except ImportError:
    _MISSING_DEPS.append("plotly")

if _MISSING_DEPS:
    # Write a minimal viz_status.json if run_dir is available, then exit.
    _error_msg = f"Required dependencies missing: {', '.join(_MISSING_DEPS)}"

    # Attempt to write status if run_dir given
    if len(sys.argv) >= 3:
        _run_dir = sys.argv[2]
        if os.path.isdir(_run_dir):
            _status = {
                "result": "failed",
                "artifacts": [],
                "elapsed_s": round(time.time() - _DEP_CHECK_START, 3),
                "error": _error_msg,
            }
            try:
                _status_path = os.path.join(_run_dir, "viz_status.json")
                with open(_status_path, "w", encoding="utf-8") as _f:
                    json.dump(_status, _f, indent=2, ensure_ascii=False)
            except OSError:
                pass

    print(f"ERROR: {_error_msg}", file=sys.stderr)
    sys.exit(1)

# ---------------------------------------------------------------------------
# Standard imports (available after dependency gate)
# ---------------------------------------------------------------------------
from pathlib import Path

# Add the parent of skills/ to sys.path so `skills._common` is importable
_SKILL_ROOT = Path(__file__).resolve().parent.parent  # skills/interactive-visualization
_SKILLS_DIR = _SKILL_ROOT.parent  # skills/
_PROJECT_ROOT = _SKILLS_DIR.parent  # project root containing skills/
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from skills._common.io import write_atomic  # noqa: E402
from skills._common.validation import load_and_validate, ContractValidationError  # noqa: E402

# Import data_loader from the same scripts directory
_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from data_loader import DataLoader, VisualizationError  # noqa: E402


def _load_schema() -> dict:
    """Load the Visualization_Command JSON schema from references/."""
    schema_path = _SKILL_ROOT / "references" / "visualization_command_schema.json"
    with open(schema_path, "r", encoding="utf-8") as f:
        return json.load(f)


def _write_viz_status(
    run_dir: str,
    result: str,
    artifacts: list[str] | None = None,
    elapsed_s: float = 0.0,
    error: str | None = None,
    server_url: str | None = None,
    pid: int | None = None,
) -> None:
    """Write viz_status.json to run_dir atomically."""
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


def main() -> None:
    """Main entry point for the visualization skill."""
    t0 = time.time()

    # -----------------------------------------------------------------------
    # 1. Parse CLI arguments
    # -----------------------------------------------------------------------
    if len(sys.argv) < 3:
        print(
            "Usage: run_visualize.py <input_json_path> <run_dir>",
            file=sys.stderr,
        )
        sys.exit(1)

    input_path = sys.argv[1]
    run_dir = sys.argv[2]

    # -----------------------------------------------------------------------
    # 2. Validate run_dir exists and is a directory (Requirement 6.5)
    # -----------------------------------------------------------------------
    if not os.path.isdir(run_dir):
        # Try to write status if possible, but run_dir may not exist
        error_msg = "invalid run_dir"
        # Cannot write to run_dir since it's invalid — report to stderr + exit
        print(f"ERROR: {error_msg}", file=sys.stderr)
        sys.exit(1)

    # -----------------------------------------------------------------------
    # 3. Load and validate Visualization_Command JSON (Requirement 6.5)
    # -----------------------------------------------------------------------
    try:
        schema = _load_schema()
        command = load_and_validate(input_path, schema)
    except (ContractValidationError, FileNotFoundError, json.JSONDecodeError) as e:
        elapsed = time.time() - t0
        error_msg = f"Command validation failed: {e}"
        _write_viz_status(run_dir, "failed", error=error_msg, elapsed_s=elapsed)
        print(f"ERROR: {error_msg}", file=sys.stderr)
        sys.exit(1)

    # -----------------------------------------------------------------------
    # 4. Load simulation data
    # -----------------------------------------------------------------------
    mode_selector = command.get("mode")
    try:
        data = DataLoader(run_dir).load(mode_selector)
    except VisualizationError as e:
        elapsed = time.time() - t0
        _write_viz_status(run_dir, "failed", error=str(e), elapsed_s=elapsed)
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    # -----------------------------------------------------------------------
    # 5. Route to appropriate backend
    # -----------------------------------------------------------------------
    try:
        from backend_router import BackendRouter  # noqa: E402
    except ImportError:
        # backend_router not yet implemented — report gracefully
        elapsed = time.time() - t0
        error_msg = "backend_router module not available"
        _write_viz_status(run_dir, "failed", error=error_msg, elapsed_s=elapsed)
        print(f"ERROR: {error_msg}", file=sys.stderr)
        sys.exit(1)

    try:
        result = BackendRouter(run_dir).execute(command, data)
    except Exception as e:
        elapsed = time.time() - t0
        error_msg = f"Backend execution failed: {e}"
        _write_viz_status(run_dir, "failed", error=error_msg, elapsed_s=elapsed)
        print(f"ERROR: {error_msg}", file=sys.stderr)
        sys.exit(1)

    # -----------------------------------------------------------------------
    # 6. Write viz_status.json
    # -----------------------------------------------------------------------
    elapsed = time.time() - t0
    _write_viz_status(
        run_dir,
        result="success" if result.ok else "failed",
        artifacts=result.artifacts,
        elapsed_s=elapsed,
        error=result.error,
        server_url=result.server_url,
        pid=result.pid,
    )

    if not result.ok:
        print(f"ERROR: {result.error}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
