# Discretize Skill Expected Output

## Input: fixture_box.json

Assembles FEM matrices from a tetrahedral mesh with PEC wall boundary conditions
for region 0 (vacuum cavity).

## Expected Output Files

### matrices.npz
- Type: NumPy compressed sparse matrix archive
- Content: COO-format sparse matrices A (curl-curl stiffness) and B (mass)
- Fields:
  - `A_i`: int32 array — row indices of matrix A
  - `A_j`: int32 array — column indices of matrix A
  - `A_v`: float64 array — values of matrix A
  - `B_i`: int32 array — row indices of matrix B
  - `B_j`: int32 array — column indices of matrix B
  - `B_v`: float64 array — values of matrix B
  - `ndof`: int32 scalar — number of degrees of freedom

### discretize_meta.json
- Fields:
  - `ndof`: integer >= 1 (number of free degrees of freedom)
  - `a_nnz`: integer >= 1 (number of nonzero entries in A)
  - `b_nnz`: integer >= 1 (number of nonzero entries in B)

### discretize_status.json
- Fields:
  - `result`: `"success"` (string, enum: "success" | "failed")
  - `artifacts`: `["matrices.npz", "discretize_meta.json"]` (array of strings)
  - `elapsed_s`: positive number (float, >= 0)

## Mathematical Invariants

- A is symmetric: ‖A − Aᵀ‖_F / ‖A‖_F < 1×10⁻¹²
- B is symmetric: ‖B − Bᵀ‖_F / ‖B‖_F < 1×10⁻¹²
- B is semi-positive-definite: minimum eigenvalue ≥ −1×10⁻¹²

## Contract Validation

- Process exit code: 0
- Output directory contains: `matrices.npz`, `discretize_meta.json`, `discretize_status.json`
- `discretize_status.json` → `result == "success"`
- `matrices.npz` → contains A_i, A_j, A_v, B_i, B_j, B_v, ndof
- `discretize_meta.json` → `ndof > 0`, `a_nnz > 0`, `b_nnz > 0`
