#!/usr/bin/env python3
"""run_discretize.py - Discretize openclaw skill entry point.

Reads .msh mesh file and material.json, validates input against the Discretize
Input Contract schema, invokes the C++ FEM assembler via pybind11 to produce
sparse matrices A (curl-curl stiffness) and B (mass), and saves them as
matrices.npz in the run directory.

Requirements addressed: 1.1, 1.2, 1.5, 1.6, 2.5, 3.6, 11.1, 11.5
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
# Discretize Input Contract JSON Schema (Inter_Skill_Contract)
# ---------------------------------------------------------------------------
DISCRETIZE_INPUT_SCHEMA = {
    "type": "object",
    "required": ["msh_path", "material_path"],
    "properties": {
        "msh_path": {"type": "string"},
        "material_path": {"type": "string"},
        "pec_walls": {"type": "boolean", "default": True},
        "region_id": {"type": "integer", "minimum": 0, "default": 0},
    },
}

SKILL_NAME = "discretize"


def _load_material_library(material_path: str):
    """Load material.json and reconstruct a MaterialLibrary via pybind11.

    The material.json file contains the serialized material library with
    cavity_default, wall_default, and by_id region materials.
    """
    import cavity.material

    with open(material_path, "r", encoding="utf-8") as f:
        mat_data = json.load(f)

    lib = cavity.material.MaterialLibrary()

    # Reconstruct cavity_default
    if "cavity_default" in mat_data:
        cd = mat_data["cavity_default"]
        mat = cavity.material.Material()
        mat.epsilon_r = cd.get("epsilon_r", 1.0)
        mat.mu_r = cd.get("mu_r", 1.0)
        mat.sigma = cd.get("sigma", 0.0)
        mat.tandelta = cd.get("tandelta", 0.0)
        mat.is_pec = cd.get("is_pec", False)
        lib.cavity_default = mat

    # Reconstruct wall_default
    if "wall_default" in mat_data:
        wd = mat_data["wall_default"]
        mat = cavity.material.Material()
        mat.epsilon_r = wd.get("epsilon_r", 1.0)
        mat.mu_r = wd.get("mu_r", 1.0)
        mat.sigma = wd.get("sigma", 0.0)
        mat.tandelta = wd.get("tandelta", 0.0)
        mat.is_pec = wd.get("is_pec", True)
        lib.wall_default = mat

    # Reconstruct by_id regions
    by_id = []
    if "by_id" in mat_data:
        for region in mat_data["by_id"]:
            mat = cavity.material.Material()
            mat.epsilon_r = region.get("epsilon_r", 1.0)
            mat.mu_r = region.get("mu_r", 1.0)
            mat.sigma = region.get("sigma", 0.0)
            mat.tandelta = region.get("tandelta", 0.0)
            mat.is_pec = region.get("is_pec", False)
            by_id.append(mat)
    lib.by_id = by_id

    return lib


def main() -> int:
    """Entry point for the discretize skill.

    Usage: python run_discretize.py <input_json_path> <run_dir>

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
        params = load_and_validate(input_path, DISCRETIZE_INPUT_SCHEMA)
    except ContractValidationError as e:
        elapsed = time.perf_counter() - start_time
        write_status(run_dir, SKILL_NAME, "failed", elapsed_s=elapsed, error=str(e))
        return 1
    except (FileNotFoundError, Exception) as e:
        elapsed = time.perf_counter() - start_time
        write_status(run_dir, SKILL_NAME, "failed", elapsed_s=elapsed, error=str(e))
        return 1

    # ------------------------------------------------------------------
    # 2. Import pybind11 modules
    #    Per Req 2.6: ImportError within 2 seconds if module unavailable
    # ------------------------------------------------------------------
    try:
        import cavity.mesh_parse
        import cavity.material
        import cavity.discretize
    except ImportError as e:
        elapsed = time.perf_counter() - start_time
        error_msg = f"Failed to import cavity modules: {e}"
        write_status(run_dir, SKILL_NAME, "failed", elapsed_s=elapsed, error=error_msg)
        return 1

    try:
        import numpy as np
    except ImportError as e:
        elapsed = time.perf_counter() - start_time
        error_msg = f"Failed to import numpy: {e}"
        write_status(run_dir, SKILL_NAME, "failed", elapsed_s=elapsed, error=error_msg)
        return 1

    # ------------------------------------------------------------------
    # 3. Parse mesh file
    # ------------------------------------------------------------------
    msh_path = params["msh_path"]
    # Resolve relative paths against run_dir
    if not Path(msh_path).is_absolute():
        msh_path = str(Path(run_dir) / msh_path)
    if not Path(msh_path).exists():
        elapsed = time.perf_counter() - start_time
        write_status(
            run_dir, SKILL_NAME, "failed",
            elapsed_s=elapsed,
            error=f"Mesh file not found: {msh_path}",
        )
        return 1

    try:
        mesh_result = cavity.mesh_parse.MeshParser.parse(msh_path)
    except (ValueError, RuntimeError) as e:
        elapsed = time.perf_counter() - start_time
        write_status(
            run_dir, SKILL_NAME, "failed",
            elapsed_s=elapsed, error=f"Mesh parse error: {e}",
        )
        return 1

    if not mesh_result.ok:
        elapsed = time.perf_counter() - start_time
        write_status(
            run_dir, SKILL_NAME, "failed",
            elapsed_s=elapsed,
            error=f"Mesh parse failed: {mesh_result.error}",
        )
        return 1

    # ------------------------------------------------------------------
    # 4. Load material library
    # ------------------------------------------------------------------
    material_path = params["material_path"]
    if not Path(material_path).is_absolute():
        material_path = str(Path(run_dir) / material_path)
    if not Path(material_path).exists():
        elapsed = time.perf_counter() - start_time
        write_status(
            run_dir, SKILL_NAME, "failed",
            elapsed_s=elapsed,
            error=f"Material file not found: {material_path}",
        )
        return 1

    try:
        material_lib = _load_material_library(material_path)
    except (json.JSONDecodeError, KeyError, TypeError) as e:
        elapsed = time.perf_counter() - start_time
        write_status(
            run_dir, SKILL_NAME, "failed",
            elapsed_s=elapsed,
            error=f"Material library load error: {e}",
        )
        return 1

    # ------------------------------------------------------------------
    # 5. Build DiscretizeInput and call Discretizer.assemble()
    # ------------------------------------------------------------------
    pec_walls = params.get("pec_walls", True)
    region_id = params.get("region_id", 0)

    try:
        disc_input = cavity.discretize.DiscretizeInput()
        disc_input.mesh = mesh_result.mesh
        disc_input.materials = material_lib
        disc_input.pec_walls = pec_walls
        disc_input.region_of_tet_default = region_id

        discretizer = cavity.discretize.Discretizer()
        result = discretizer.assemble(disc_input)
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
            elapsed_s=elapsed, error=f"Unexpected error during assembly: {e}",
        )
        return 1

    # ------------------------------------------------------------------
    # 6. Check result
    # ------------------------------------------------------------------
    if not result.ok:
        elapsed = time.perf_counter() - start_time
        write_status(
            run_dir, SKILL_NAME, "failed",
            elapsed_s=elapsed, error=result.error,
        )
        return 1

    if result.empty():
        elapsed = time.perf_counter() - start_time
        write_status(
            run_dir, SKILL_NAME, "failed",
            elapsed_s=elapsed,
            error="Assembly produced empty result (ndof=0)",
        )
        return 1

    # ------------------------------------------------------------------
    # 7. Save sparse matrices as .npz (COO triplets)
    # ------------------------------------------------------------------
    try:
        matrices_path = str(Path(run_dir) / "matrices.npz")
        np.savez(
            matrices_path,
            A_i=np.array(result.A.i, dtype=np.int32),
            A_j=np.array(result.A.j, dtype=np.int32),
            A_v=np.array(result.A.v, dtype=np.float64),
            B_i=np.array(result.B.i, dtype=np.int32),
            B_j=np.array(result.B.j, dtype=np.int32),
            B_v=np.array(result.B.v, dtype=np.float64),
            ndof=np.array(result.ndof, dtype=np.int32),
        )
    except Exception as e:
        elapsed = time.perf_counter() - start_time
        write_status(
            run_dir, SKILL_NAME, "failed",
            elapsed_s=elapsed,
            error=f"Failed to save matrices.npz: {e}",
        )
        return 1

    # ------------------------------------------------------------------
    # 8. Write discretize_meta.json
    # ------------------------------------------------------------------
    meta = {
        "ndof": result.ndof,
        "a_nnz": len(result.A.i),
        "b_nnz": len(result.B.i),
    }
    meta_json = json.dumps(meta, indent=2, ensure_ascii=False)
    meta_path = str(Path(run_dir) / "discretize_meta.json")
    write_atomic(meta_path, meta_json)

    # ------------------------------------------------------------------
    # 9. Write status JSON
    # ------------------------------------------------------------------
    elapsed = time.perf_counter() - start_time
    artifacts = ["matrices.npz", "discretize_meta.json"]
    write_status(
        run_dir, SKILL_NAME, "success",
        artifacts=artifacts, elapsed_s=elapsed,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
