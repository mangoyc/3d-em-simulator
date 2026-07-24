#!/usr/bin/env python3
"""run_solve.py - Solve openclaw skill entry point.

Reads JSON input parameters, validates against the Solve Input Contract schema,
loads sparse matrices from .npz, reconstructs CooMatrix objects, invokes the
C++ eigenvalue solver via pybind11, and writes modes.json + status JSON.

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
# Solve Input Contract JSON Schema (Inter_Skill_Contract)
# ---------------------------------------------------------------------------
SOLVE_INPUT_SCHEMA = {
    "type": "object",
    "required": ["matrices_path", "ndof"],
    "properties": {
        "matrices_path": {"type": "string"},
        "ndof": {"type": "integer", "minimum": 1},
        "n_modes": {"type": "integer", "minimum": 1, "default": 6},
        "c": {"type": "number", "default": 299792458.0},
    },
}

SKILL_NAME = "solve"


def main() -> int:
    """Entry point for the solve skill.

    Usage: python run_solve.py <input_json_path> <run_dir>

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
        params = load_and_validate(input_path, SOLVE_INPUT_SCHEMA)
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
        import cavity.discretize  # noqa: E402 - provides CooMatrix type
        import cavity.solve  # noqa: E402
    except ImportError as e:
        elapsed = time.perf_counter() - start_time
        error_msg = f"Failed to import cavity.solve: {e}"
        write_status(run_dir, SKILL_NAME, "failed", elapsed_s=elapsed, error=error_msg)
        return 1

    # ------------------------------------------------------------------
    # 3. Extract parameters with defaults
    # ------------------------------------------------------------------
    matrices_path = params["matrices_path"]
    ndof = params["ndof"]
    n_modes = params.get("n_modes", 6)
    c = params.get("c", 299792458.0)

    # ------------------------------------------------------------------
    # 4. Load sparse matrices from .npz file
    # ------------------------------------------------------------------
    try:
        # Resolve matrices_path relative to run_dir if not absolute
        mat_path = Path(matrices_path)
        if not mat_path.is_absolute():
            mat_path = Path(run_dir) / mat_path

        data = np.load(str(mat_path))

        # Reconstruct CooMatrix A
        A = cavity.discretize.CooMatrix()
        A.rows = int(ndof)
        A.cols = int(ndof)
        A.i = data["A_i"].astype(int).tolist()
        A.j = data["A_j"].astype(int).tolist()
        A.v = data["A_v"].astype(float).tolist()

        # Reconstruct CooMatrix B
        B = cavity.discretize.CooMatrix()
        B.rows = int(ndof)
        B.cols = int(ndof)
        B.i = data["B_i"].astype(int).tolist()
        B.j = data["B_j"].astype(int).tolist()
        B.v = data["B_v"].astype(float).tolist()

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
    except Exception as e:
        elapsed = time.perf_counter() - start_time
        write_status(
            run_dir, SKILL_NAME, "failed",
            elapsed_s=elapsed,
            error=f"Error loading matrices: {e}",
        )
        return 1

    # ------------------------------------------------------------------
    # 5. Build SolveInput and invoke solver
    #    The C++ reference solver uses a DENSE O(n^3) shift-invert inner solve
    #    (coo_to_dense + Gaussian elimination). It is only safe for small
    #    reference meshes: at ~9540 DOF it allocates ~700 MB and crashes.
    #    For any realistically sized mesh we go STRAIGHT to the sparse scipy
    #    eigsh (ARPACK) path (Path A), which is both fast and stable.
    # ------------------------------------------------------------------
    # Above this DOF count the dense C++ path is skipped entirely.
    DENSE_SOLVE_MAX_DOF = 1500

    result = None
    use_scipy_fallback = ndof > DENSE_SOLVE_MAX_DOF

    if not use_scipy_fallback:
        try:
            solve_input = cavity.solve.SolveInput()
            solve_input.A = A
            solve_input.B = B
            solve_input.ndof = ndof
            solve_input.n_modes = n_modes
            solve_input.c = c

            result = cavity.solve.solve(solve_input)

            # Check if C++ solver produced valid results (no NaN)
            if result.ok and result.modes:
                import math
                for mode in result.modes:
                    if math.isnan(mode.omega) or mode.omega <= 0:
                        use_scipy_fallback = True
                        break
                    if any(math.isnan(v) for v in mode.field):
                        use_scipy_fallback = True
                        break
            elif not result.ok:
                use_scipy_fallback = True

        except (ValueError, RuntimeError, IndexError, Exception) as e:
            # C++ solver failed — try scipy fallback
            use_scipy_fallback = True

    # ------------------------------------------------------------------
    # 5b. Scipy ARPACK fallback solver (generalized eigenvalue problem)
    # ------------------------------------------------------------------
    if use_scipy_fallback:
        try:
            from scipy.sparse import coo_matrix
            from scipy.sparse.linalg import eigsh

            # Reconstruct scipy sparse matrices from the loaded data
            mat_path = Path(matrices_path)
            if not mat_path.is_absolute():
                mat_path = Path(run_dir) / mat_path
            npz_data = np.load(str(mat_path))

            A_i = npz_data["A_i"].astype(np.int32)
            A_j = npz_data["A_j"].astype(np.int32)
            A_v = npz_data["A_v"].astype(np.float64)
            B_i = npz_data["B_i"].astype(np.int32)
            B_j = npz_data["B_j"].astype(np.int32)
            B_v = npz_data["B_v"].astype(np.float64)

            # Filter out NaN entries from both matrices
            valid_A = np.isfinite(A_v)
            valid_B = np.isfinite(B_v)
            A_i, A_j, A_v = A_i[valid_A], A_j[valid_A], A_v[valid_A]
            B_i, B_j, B_v = B_i[valid_B], B_j[valid_B], B_v[valid_B]

            A_sp = coo_matrix((A_v, (A_i, A_j)), shape=(ndof, ndof)).tocsc()
            B_sp = coo_matrix((B_v, (B_i, B_j)), shape=(ndof, ndof)).tocsc()

            # Make matrices symmetric (upper triangle → full)
            A_sp = (A_sp + A_sp.T) / 2.0
            B_sp = (B_sp + B_sp.T) / 2.0

            # Identify DOFs that have valid (non-zero) diagonal in both A and B
            A_diag = np.array(A_sp.diagonal()).flatten()
            B_diag = np.array(B_sp.diagonal()).flatten()
            valid_dofs = np.where(
                np.isfinite(A_diag) & np.isfinite(B_diag) &
                (np.abs(A_diag) > 1e-30) & (np.abs(B_diag) > 1e-30)
            )[0]

            if len(valid_dofs) < n_modes + 1:
                raise ValueError(
                    f"Only {len(valid_dofs)} valid DOFs found, need at least {n_modes + 1}"
                )

            # Extract submatrix for valid DOFs only
            A_sub = A_sp[valid_dofs][:, valid_dofs]
            B_sub = B_sp[valid_dofs][:, valid_dofs]

            # Solve generalized eigenvalue problem: A x = lambda B x
            k = min(n_modes, len(valid_dofs) - 2)
            if k < 1:
                raise ValueError(
                    f"Not enough valid DOFs ({len(valid_dofs)}) to compute {n_modes} modes"
                )

            # The curl-curl pencil A x = lambda B x has a large null space
            # (gradient fields, lambda = 0) from the PEC formulation.  We want
            # the SMALLEST POSITIVE lambda (lowest physical resonances).  A
            # positive shift well BELOW the target eigenvalue (sigma=1e3, far
            # smaller than the lowest physical lambda ~1.7e4) with Cayley mode
            # maps each physical lambda -> mu = lambda/(lambda-sigma), which is
            # LARGEST for the smallest positive lambda, while the null-space
            # lambda=0 maps to mu=0 and is excluded by which='LM'.  This is both
            # fast and stable; which='SM' would instead converge to spurious
            # zero modes, and sigma=0 degenerates on the singular B.
            eigenvalues = eigenvectors = None
            last_err = None
            for attempt in (
                dict(k=k, M=B_sub, sigma=1000.0, mode='cayley', which='LM'),
                dict(k=k, M=B_sub, sigma=100.0, mode='cayley', which='LM'),
            ):
                try:
                    eigenvalues, eigenvectors = eigsh(A_sub, **attempt)
                    break
                except Exception as e:  # try next strategy
                    last_err = e
                    continue
            if eigenvalues is None:
                raise RuntimeError(f"eigsh failed: {last_err}")

            # Sort by eigenvalue (ascending positive)
            idx = np.argsort(eigenvalues)
            eigenvalues = eigenvalues[idx]
            eigenvectors = eigenvectors[:, idx]

            # Filter positive eigenvalues (physical modes have omega^2 > 0)
            positive_mask = eigenvalues > 1e-10
            eigenvalues = eigenvalues[positive_mask]
            eigenvectors = eigenvectors[:, positive_mask]

            n_found = min(n_modes, len(eigenvalues))

            # Expand eigenvectors back to full DOF space
            modes_list = []
            for i in range(n_found):
                omega_sq = eigenvalues[i]
                # lambda = omega^2 / c^2  ->  omega = c * sqrt(lambda)
                omega = c * np.sqrt(abs(omega_sq))
                freq = omega / (2.0 * np.pi)

                # Map sub-DOF eigenvector back to full DOF space
                full_field = np.zeros(ndof)
                full_field[valid_dofs] = eigenvectors[:, i]

                modes_list.append({
                    "index": i,
                    "omega": float(omega),
                    "f": float(freq),
                    "field": full_field.tolist(),
                })

            # Write modes.json
            modes_data = {"modes": modes_list}
            modes_json = json.dumps(modes_data, indent=2, ensure_ascii=False)
            modes_path_out = str(Path(run_dir) / "modes.json")
            write_atomic(modes_path_out, modes_json)

            elapsed = time.perf_counter() - start_time
            artifacts = ["modes.json"]
            write_status(
                run_dir, SKILL_NAME, "success",
                artifacts=artifacts, elapsed_s=elapsed,
            )
            return 0

        except Exception as e:
            elapsed = time.perf_counter() - start_time
            write_status(
                run_dir, SKILL_NAME, "failed",
                elapsed_s=elapsed,
                error=f"Scipy fallback solver failed: {e}",
            )
            return 1

    # ------------------------------------------------------------------
    # 6. Check result
    # ------------------------------------------------------------------
    elapsed = time.perf_counter() - start_time

    if not result.ok:
        write_status(
            run_dir, SKILL_NAME, "failed",
            elapsed_s=elapsed, error=result.error,
        )
        return 1

    # ------------------------------------------------------------------
    # 7. Serialize modes to modes.json
    # ------------------------------------------------------------------
    try:
        modes_data = {
            "modes": [
                {
                    "index": mode.index,
                    "omega": mode.omega,
                    "f": mode.f,
                    "field": list(mode.field),
                }
                for mode in result.modes
            ]
        }

        modes_json = json.dumps(modes_data, indent=2, ensure_ascii=False)
        modes_path = str(Path(run_dir) / "modes.json")
        write_atomic(modes_path, modes_json)

    except Exception as e:
        elapsed = time.perf_counter() - start_time
        write_status(
            run_dir, SKILL_NAME, "failed",
            elapsed_s=elapsed,
            error=f"Failed to write modes.json: {e}",
        )
        return 1

    # ------------------------------------------------------------------
    # 8. Write status JSON with artifacts
    # ------------------------------------------------------------------
    artifacts = ["modes.json"]
    write_status(
        run_dir, SKILL_NAME, "success",
        artifacts=artifacts, elapsed_s=elapsed,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
