---
name: "solve"
description: "Generalized eigenvalue solver for electromagnetic cavity resonant modes"
version: "0.1.0"
allowed-tools:
  - Read
  - Write
metadata:
  author: "cavity-team"
  license: "BSD-3-Clause"
---

# Solve Skill

Generalized eigenvalue solver — computes electromagnetic cavity resonant modes by solving the generalized eigenproblem Ax = λBx, where A is the curl-curl stiffness matrix and B is the mass matrix.

## Capabilities

- **Reference inverse-iteration solver**: Self-contained dense solver for small meshes, no external dependencies.
- **SLEPc production solver**: High-performance sparse eigensolver using SLEPc/PETSc (when compiled in).
- **Unified entry point**: Automatically selects the best available solver backend.

## Input Parameters

The skill accepts a JSON input file with the following fields:

| Parameter       | Type    | Required | Default      | Description                          |
|-----------------|---------|----------|--------------|--------------------------------------|
| `matrices_path` | string  | yes      | —            | Path to matrices.npz (A, B sparse)   |
| `ndof`          | integer | yes      | —            | Number of free degrees of freedom    |
| `n_modes`       | integer | no       | 6            | Number of eigenmodes to compute      |
| `c`             | number  | no       | 299792458.0  | Speed of light in m/s                |

### Example Input

```json
{
  "matrices_path": "work/box_te101/matrices.npz",
  "ndof": 36,
  "n_modes": 6,
  "c": 299792458.0
}
```

## Output Artifacts

| File                | Format | Description                                   |
|---------------------|--------|-----------------------------------------------|
| `modes.json`        | JSON   | Computed eigenmodes with frequencies and fields|
| `solve_status.json` | JSON   | Execution status                              |

### modes.json Structure

```json
{
  "modes": [
    {
      "index": 0,
      "omega": 31415926535.89,
      "f": 5000000000.0,
      "field": [0.1, -0.2, 0.3, ...]
    }
  ]
}
```

### Status JSON

- `result`: `"success"` or `"failed"`
- `artifacts`: list of output file paths
- `elapsed_s`: execution time in seconds
- `error`: error message (only when failed)

## How to Run

```bash
python scripts/run_solve.py <input.json> <run_dir>
```

Where:
- `<input.json>` — path to the JSON input file conforming to the Solve Input Contract
- `<run_dir>` — directory where output artifacts will be written

## Solver Details

The generalized eigenproblem is:

    A·x = λ·B·x

Where:
- A: curl-curl stiffness matrix (symmetric)
- B: mass matrix (symmetric, semi-positive-definite)
- λ: eigenvalue (squared angular frequency normalized by c²)
- x: eigenvector (field distribution on free DOFs)

Resonant frequencies are computed as:

    f = c · sqrt(λ) / (2π)

## Dependencies

- `cavity.solve` pybind11 module (C++ eigenvalue solver core)
- `cavity.discretize` pybind11 module (for CooMatrix type)
- NumPy (for loading matrices.npz)
- SLEPc/PETSc (optional, for production-scale problems)
