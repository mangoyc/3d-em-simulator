#!/usr/bin/env python3
"""run_post.py - Post-processing openclaw skill entry point.

Reads JSON input parameters, validates against the Post Input Contract schema,
loads solve results (modes.json), mesh (.msh), discretize matrices (.npz), and
materials (material.json), reconstructs the PostInput structure, invokes the
C++ post-processing via pybind11, and writes field.vtk + post_summary.json +
post_status.json.

Requirements addressed: 1.1, 1.2, 1.5, 1.6, 2.5, 3.6, 11.1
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
# Post Input Contract JSON Schema (Inter_Skill_Contract)
# ---------------------------------------------------------------------------
POST_INPUT_SCHEMA = {
    "type": "object",
    "required": ["modes_path", "msh_path", "matrices_path", "material_path", "ndof"],
    "properties": {
        "modes_path": {"type": "string"},
        "msh_path": {"type": "string"},
        "matrices_path": {"type": "string"},
        "material_path": {"type": "string"},
        "ndof": {"type": "integer", "minimum": 1},
        "c": {"type": "number", "default": 299792458.0},
    },
}

SKILL_NAME = "post"


def main() -> int:
    """Entry point for the post skill.

    Usage: python run_post.py <input_json_path> <run_dir>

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
        params = load_and_validate(input_path, POST_INPUT_SCHEMA)
    except ContractValidationError as e:
        elapsed = time.perf_counter() - start_time
        write_status(run_dir, SKILL_NAME, "failed", elapsed_s=elapsed, error=str(e))
        return 1
    except (FileNotFoundError, Exception) as e:
        elapsed = time.perf_counter() - start_time
        write_status(run_dir, SKILL_NAME, "failed", elapsed_s=elapsed, error=str(e))
        return 1

    # ------------------------------------------------------------------
    # 2. Import required modules
    #    Per Req 2.6: ImportError within 2 seconds if module unavailable
    # ------------------------------------------------------------------
    try:
        import numpy as np
    except ImportError as e:
        elapsed = time.perf_counter() - start_time
        error_msg = f"Failed to import numpy: {e}"
        write_status(run_dir, SKILL_NAME, "failed", elapsed_s=elapsed, error=error_msg)
        return 1

    try:
        import cavity.post
        import cavity.solve
        import cavity.mesh_parse
        import cavity.discretize
        import cavity.material
    except ImportError as e:
        elapsed = time.perf_counter() - start_time
        error_msg = f"Failed to import cavity modules: {e}"
        write_status(run_dir, SKILL_NAME, "failed", elapsed_s=elapsed, error=error_msg)
        return 1

    # ------------------------------------------------------------------
    # 3. Extract parameters with defaults
    # ------------------------------------------------------------------
    modes_path = params["modes_path"]
    msh_path = params["msh_path"]
    matrices_path = params["matrices_path"]
    material_path = params["material_path"]
    ndof = params["ndof"]
    c = params.get("c", 299792458.0)

    # Helper: resolve path relative to run_dir if not absolute
    def resolve_path(p: str) -> Path:
        path = Path(p)
        if not path.is_absolute():
            path = Path(run_dir) / path
        return path

    # ------------------------------------------------------------------
    # 4. Load modes.json → reconstruct SolveResult with Mode objects
    # ------------------------------------------------------------------
    try:
        modes_file = resolve_path(modes_path)
        with open(str(modes_file), "r", encoding="utf-8") as f:
            modes_data = json.load(f)

        solve_result = cavity.solve.SolveResult()
        solve_result.ok = True

        modes_list = []
        for m in modes_data["modes"]:
            mode = cavity.solve.Mode()
            mode.index = int(m["index"])
            mode.omega = float(m["omega"]) if not np.isnan(m["omega"]) else 0.0
            mode.f = float(m["f"]) if not np.isnan(m["f"]) else 0.0
            # Replace NaN in field with 0 to prevent C++ crash
            field_raw = m["field"]
            field_clean = [float(v) if np.isfinite(v) else 0.0 for v in field_raw]
            mode.field = field_clean
            modes_list.append(mode)

        solve_result.modes = modes_list

    except FileNotFoundError:
        elapsed = time.perf_counter() - start_time
        write_status(
            run_dir, SKILL_NAME, "failed",
            elapsed_s=elapsed,
            error=f"Modes file not found: {modes_path}",
        )
        return 1
    except (KeyError, ValueError, json.JSONDecodeError) as e:
        elapsed = time.perf_counter() - start_time
        write_status(
            run_dir, SKILL_NAME, "failed",
            elapsed_s=elapsed,
            error=f"Invalid modes.json format: {e}",
        )
        return 1

    # ------------------------------------------------------------------
    # 5. Parse mesh via MeshParser.parse()
    # ------------------------------------------------------------------
    try:
        msh_file = resolve_path(msh_path)
        mesh_result = cavity.mesh_parse.MeshParser.parse(str(msh_file))

        if not mesh_result.ok:
            elapsed = time.perf_counter() - start_time
            write_status(
                run_dir, SKILL_NAME, "failed",
                elapsed_s=elapsed,
                error=f"Mesh parse failed: {mesh_result.error}",
            )
            return 1

        mesh = mesh_result.mesh

    except FileNotFoundError:
        elapsed = time.perf_counter() - start_time
        write_status(
            run_dir, SKILL_NAME, "failed",
            elapsed_s=elapsed,
            error=f"Mesh file not found: {msh_path}",
        )
        return 1
    except (ValueError, RuntimeError) as e:
        elapsed = time.perf_counter() - start_time
        write_status(
            run_dir, SKILL_NAME, "failed",
            elapsed_s=elapsed,
            error=f"Mesh parse error: {e}",
        )
        return 1

    # ------------------------------------------------------------------
    # 6. Load matrices.npz → reconstruct DiscretizeResult
    # ------------------------------------------------------------------
    try:
        mat_file = resolve_path(matrices_path)
        data = np.load(str(mat_file))

        disc_result = cavity.discretize.DiscretizeResult()
        disc_result.ok = True
        disc_result.ndof = ndof

        # Reconstruct CooMatrix A
        A = cavity.discretize.CooMatrix()
        A.rows = ndof
        A.cols = ndof
        A.i = data["A_i"].astype(int).tolist()
        A.j = data["A_j"].astype(int).tolist()
        A.v = data["A_v"].astype(float).tolist()
        disc_result.A = A

        # Reconstruct CooMatrix B
        B = cavity.discretize.CooMatrix()
        B.rows = ndof
        B.cols = ndof
        B.i = data["B_i"].astype(int).tolist()
        B.j = data["B_j"].astype(int).tolist()
        B.v = data["B_v"].astype(float).tolist()
        disc_result.B = B

        # Load free_dof mapping if present
        if "free_dof" in data:
            disc_result.free_dof = data["free_dof"].astype(int).tolist()
        else:
            # Default: identity mapping (edge i -> DOF i)
            # The number of edges comes from the mesh parse result
            n_edges = len(mesh.edges) if hasattr(mesh, 'edges') else ndof
            disc_result.free_dof = list(range(n_edges))

    except FileNotFoundError:
        elapsed = time.perf_counter() - start_time
        write_status(
            run_dir, SKILL_NAME, "failed",
            elapsed_s=elapsed,
            error=f"Matrices file not found: {matrices_path}",
        )
        return 1
    except (KeyError, ValueError) as e:
        elapsed = time.perf_counter() - start_time
        write_status(
            run_dir, SKILL_NAME, "failed",
            elapsed_s=elapsed,
            error=f"Invalid matrices.npz format: {e}",
        )
        return 1

    # ------------------------------------------------------------------
    # 7. Load material.json → reconstruct MaterialLibrary
    # ------------------------------------------------------------------
    try:
        mat_json_file = resolve_path(material_path)
        with open(str(mat_json_file), "r", encoding="utf-8") as f:
            mat_data = json.load(f)

        mat_lib = cavity.material.MaterialLibrary()

        # Reconstruct cavity_default
        if "cavity_default" in mat_data:
            cd = mat_data["cavity_default"]
            mat_lib.cavity_default.epsilon_r = float(cd.get("epsilon_r", 1.0))
            mat_lib.cavity_default.mu_r = float(cd.get("mu_r", 1.0))
            mat_lib.cavity_default.sigma = float(cd.get("sigma", 0.0))
            mat_lib.cavity_default.tandelta = float(cd.get("tandelta", 0.0))
            mat_lib.cavity_default.is_pec = bool(cd.get("is_pec", False))

        # Reconstruct wall_default
        if "wall_default" in mat_data:
            wd = mat_data["wall_default"]
            mat_lib.wall_default.epsilon_r = float(wd.get("epsilon_r", 1.0))
            mat_lib.wall_default.mu_r = float(wd.get("mu_r", 1.0))
            mat_lib.wall_default.sigma = float(wd.get("sigma", 0.0))
            mat_lib.wall_default.tandelta = float(wd.get("tandelta", 0.0))
            mat_lib.wall_default.is_pec = bool(wd.get("is_pec", True))

        # Reconstruct by_id materials
        if "by_id" in mat_data:
            mat_lib.by_id = []
            for entry in mat_data["by_id"]:
                m = cavity.material.Material()
                m.epsilon_r = float(entry.get("epsilon_r", 1.0))
                m.mu_r = float(entry.get("mu_r", 1.0))
                m.sigma = float(entry.get("sigma", 0.0))
                m.tandelta = float(entry.get("tandelta", 0.0))
                m.is_pec = bool(entry.get("is_pec", False))
                mat_lib.by_id.append(m)

    except FileNotFoundError:
        elapsed = time.perf_counter() - start_time
        write_status(
            run_dir, SKILL_NAME, "failed",
            elapsed_s=elapsed,
            error=f"Material file not found: {material_path}",
        )
        return 1
    except (KeyError, ValueError, json.JSONDecodeError) as e:
        elapsed = time.perf_counter() - start_time
        write_status(
            run_dir, SKILL_NAME, "failed",
            elapsed_s=elapsed,
            error=f"Invalid material.json format: {e}",
        )
        return 1

    # ------------------------------------------------------------------
    # 8. Build PostInput and call cavity.post.post_process(input, run_dir)
    # ------------------------------------------------------------------
    try:
        post_input = cavity.post.PostInput()
        post_input.solve = solve_result
        post_input.mesh = mesh
        post_input.discretize = disc_result
        post_input.materials = mat_lib
        post_input.c = c

        post_result = cavity.post.post_process(post_input, run_dir)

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
            elapsed_s=elapsed, error=f"Unexpected post-processing error: {e}",
        )
        return 1

    # ------------------------------------------------------------------
    # 9. Check result
    # ------------------------------------------------------------------
    elapsed = time.perf_counter() - start_time

    if not post_result.ok:
        write_status(
            run_dir, SKILL_NAME, "failed",
            elapsed_s=elapsed, error=post_result.error,
        )
        return 1

    # ------------------------------------------------------------------
    # 10. Write post_summary.json (modes with f, Q_total, Q_conductor,
    #     Q_dielectric, label)
    # ------------------------------------------------------------------
    try:
        summary_data = {
            "modes": [
                {
                    "index": mr.index,
                    "f": mr.f,
                    "Q_total": mr.Q_total,
                    "Q_conductor": mr.Q_conductor,
                    "Q_dielectric": mr.Q_dielectric,
                    "label": mr.label,
                }
                for mr in post_result.modes
            ]
        }

        summary_json = json.dumps(summary_data, indent=2, ensure_ascii=False)
        summary_path = str(Path(run_dir) / "post_summary.json")
        write_atomic(summary_path, summary_json)

    except Exception as e:
        elapsed = time.perf_counter() - start_time
        write_status(
            run_dir, SKILL_NAME, "failed",
            elapsed_s=elapsed,
            error=f"Failed to write post_summary.json: {e}",
        )
        return 1

    # ------------------------------------------------------------------
    # 11. Write post_status.json with artifacts
    # ------------------------------------------------------------------
    artifacts = ["field.vtk", "post_summary.json"]
    write_status(
        run_dir, SKILL_NAME, "success",
        artifacts=artifacts, elapsed_s=elapsed,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
