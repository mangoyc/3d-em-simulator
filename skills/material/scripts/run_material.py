#!/usr/bin/env python3
"""run_material.py - Material library builder openclaw skill entry point.

Creates a material library with permittivity, permeability, conductivity,
and loss tangent for cavity (vacuum) and wall (PEC) regions.

Requirements addressed: 1.1, 1.2, 1.5, 1.6, 2.5, 3.6, 11.1
"""
import sys
import time
from pathlib import Path

# Ensure _common utilities are importable
_skills_dir = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(_skills_dir))

import json
from skills._common.io import write_atomic, write_status
from skills._common.validation import load_and_validate, ContractValidationError

# --- Input schema for material skill ---
MATERIAL_INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "epsilon_r": {
            "type": "number",
            "exclusiveMinimum": 0,
            "default": 1.0,
            "description": "Relative permittivity of cavity interior",
        },
        "mu_r": {
            "type": "number",
            "exclusiveMinimum": 0,
            "default": 1.0,
            "description": "Relative permeability of cavity interior",
        },
        "sigma_wall": {
            "type": "number",
            "minimum": 0,
            "default": 58000000.0,
            "description": "Wall conductivity in S/m",
        },
        "tandelta": {
            "type": "number",
            "minimum": 0,
            "default": 0.0,
            "description": "Dielectric loss tangent",
        },
    },
    "additionalProperties": False,
}


def _material_to_dict(mat) -> dict:
    """Convert a cavity.material.Material object to a JSON-serializable dict."""
    return {
        "epsilon_r": float(mat.epsilon_r),
        "mu_r": float(mat.mu_r),
        "sigma": float(mat.sigma),
        "tandelta": float(mat.tandelta),
        "is_pec": bool(mat.is_pec),
    }


def main() -> int:
    if len(sys.argv) < 3:
        print("Usage: run_material.py <input.json> <run_dir>", file=sys.stderr)
        return 1

    input_path = sys.argv[1]
    run_dir = sys.argv[2]

    # Ensure run_dir exists
    Path(run_dir).mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()

    # 1. Load and validate input JSON
    try:
        params = load_and_validate(input_path, MATERIAL_INPUT_SCHEMA)
    except ContractValidationError as e:
        elapsed = time.perf_counter() - t0
        write_status(run_dir, "material", "failed", elapsed_s=elapsed, error=str(e))
        return 1
    except (FileNotFoundError, json.JSONDecodeError) as e:
        elapsed = time.perf_counter() - t0
        write_status(run_dir, "material", "failed", elapsed_s=elapsed, error=str(e))
        return 1

    # 2. Apply defaults for optional parameters
    epsilon_r = params.get("epsilon_r", 1.0)
    mu_r = params.get("mu_r", 1.0)
    sigma_wall = params.get("sigma_wall", 58000000.0)
    tandelta = params.get("tandelta", 0.0)

    # 3. Import cavity.material pybind11 module
    try:
        import cavity.material  # noqa: E402
    except ImportError as e:
        elapsed = time.perf_counter() - t0
        error_msg = f"Failed to import cavity.material: {e}"
        write_status(run_dir, "material", "failed", elapsed_s=elapsed, error=error_msg)
        return 1

    # 4. Call C++ core: build default material library
    try:
        lib = cavity.material.MaterialBuilder.make_default_library()
    except (ValueError, RuntimeError) as e:
        elapsed = time.perf_counter() - t0
        write_status(run_dir, "material", "failed", elapsed_s=elapsed, error=str(e))
        return 1

    # 5. Apply user overrides to cavity_default
    lib.cavity_default.epsilon_r = epsilon_r
    lib.cavity_default.mu_r = mu_r
    lib.cavity_default.tandelta = tandelta

    # Apply wall conductivity override
    lib.wall_default.sigma = sigma_wall

    # Update region 0 (cavity) in by_id to match cavity_default
    if len(lib.by_id) > 0:
        lib.by_id[0].epsilon_r = epsilon_r
        lib.by_id[0].mu_r = mu_r
        lib.by_id[0].tandelta = tandelta

    # 6. Serialize MaterialLibrary to material.json
    material_data = {
        "cavity_default": _material_to_dict(lib.cavity_default),
        "wall_default": _material_to_dict(lib.wall_default),
        "by_id": [_material_to_dict(m) for m in lib.by_id],
    }

    material_json = json.dumps(material_data, indent=2, ensure_ascii=False)
    material_path = str(Path(run_dir) / "material.json")
    write_atomic(material_path, material_json)

    # 7. Write status
    elapsed = time.perf_counter() - t0
    write_status(
        run_dir,
        "material",
        "success",
        artifacts=["material.json"],
        elapsed_s=elapsed,
    )

    return 0


if __name__ == "__main__":
    sys.exit(main())
