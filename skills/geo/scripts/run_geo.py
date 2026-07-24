#!/usr/bin/env python3
"""run_geo.py - Geo openclaw skill entry point.

Reads JSON input parameters, validates against the Geo Input Contract schema,
invokes the C++ geometry builder via pybind11 to produce a .brep file,
and writes status JSON to the run directory.

Requirements addressed: 2.5, 2.7, 3.1, 3.2, 3.6, 11.1
"""

import sys
import time
from pathlib import Path

# Add project root to path for skills._common imports
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from skills._common.io import write_status
from skills._common.validation import load_and_validate, ContractValidationError

# ---------------------------------------------------------------------------
# Geo Input Contract JSON Schema (Inter_Skill_Contract)
# ---------------------------------------------------------------------------
GEO_INPUT_SCHEMA = {
    "type": "object",
    "required": ["type"],
    "properties": {
        "type": {"enum": ["box", "cylinder", "step"]},
        "w": {"type": "number", "exclusiveMinimum": 0, "description": "width (m)"},
        "h": {"type": "number", "exclusiveMinimum": 0, "description": "height (m)"},
        "d": {"type": "number", "exclusiveMinimum": 0, "description": "depth (m)"},
        "r": {"type": "number", "exclusiveMinimum": 0, "description": "radius (m) for cylinder"},
        "step_path": {"type": "string", "description": "path to STEP file"},
    },
    "allOf": [
        {
            "if": {"properties": {"type": {"const": "box"}}},
            "then": {"required": ["w", "h", "d"]},
        },
        {
            "if": {"properties": {"type": {"const": "cylinder"}}},
            "then": {"required": ["r", "h"]},
        },
        {
            "if": {"properties": {"type": {"const": "step"}}},
            "then": {"required": ["step_path"]},
        },
    ],
}

SKILL_NAME = "geo"


def main() -> int:
    """Entry point for the geo skill.

    Usage: python run_geo.py <input_json_path> <run_dir>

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
        params = load_and_validate(input_path, GEO_INPUT_SCHEMA)
    except ContractValidationError as e:
        elapsed = time.perf_counter() - start_time
        write_status(run_dir, SKILL_NAME, "failed", elapsed_s=elapsed, error=str(e))
        return 1
    except (FileNotFoundError, Exception) as e:
        elapsed = time.perf_counter() - start_time
        write_status(run_dir, SKILL_NAME, "failed", elapsed_s=elapsed, error=str(e))
        return 1

    # ------------------------------------------------------------------
    # 2. Import cavity.geo (pybind11 bridge)
    #    Per Req 2.6: ImportError within 2 seconds if module unavailable
    # ------------------------------------------------------------------
    try:
        import cavity.geo  # noqa: E402
    except ImportError as e:
        elapsed = time.perf_counter() - start_time
        error_msg = f"Failed to import cavity.geo: {e}"
        write_status(run_dir, SKILL_NAME, "failed", elapsed_s=elapsed, error=error_msg)
        return 1

    # ------------------------------------------------------------------
    # 3. Build GeometrySpec from validated params
    # ------------------------------------------------------------------
    geo_type = params["type"]

    try:
        if geo_type == "box":
            spec = cavity.geo.GeometrySpec()
            spec.kind = cavity.geo.GeometryKind.Box
            spec.box = cavity.geo.BoxSpec(
                w=params["w"], h=params["h"], d=params["d"]
            )
            result = cavity.geo.GeometryBuilder.build(spec, run_dir, "geometry")

        elif geo_type == "cylinder":
            spec = cavity.geo.GeometrySpec()
            spec.kind = cavity.geo.GeometryKind.Cylinder
            spec.cylinder = cavity.geo.CylinderSpec(
                r=params["r"], h=params["h"]
            )
            result = cavity.geo.GeometryBuilder.build(spec, run_dir, "geometry")

        elif geo_type == "step":
            step_path = params["step_path"]
            result = cavity.geo.GeometryBuilder.import_step(
                step_path, run_dir, "geometry"
            )
        else:
            # Should not reach here due to schema validation
            elapsed = time.perf_counter() - start_time
            write_status(
                run_dir, SKILL_NAME, "failed",
                elapsed_s=elapsed,
                error=f"Unknown geometry type: {geo_type}",
            )
            return 1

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
    # 4. Check result
    # ------------------------------------------------------------------
    elapsed = time.perf_counter() - start_time

    if not result.ok:
        write_status(
            run_dir, SKILL_NAME, "failed",
            elapsed_s=elapsed, error=result.error,
        )
        return 1

    # ------------------------------------------------------------------
    # 5. Write status JSON with artifacts
    # ------------------------------------------------------------------
    artifacts = ["geometry.brep"]
    write_status(
        run_dir, SKILL_NAME, "success",
        artifacts=artifacts, elapsed_s=elapsed,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
