# Eigenvalue Solvers Reference

## Generalized Eigenproblem

The solve skill computes the generalized eigenproblem:

    A·x = λ·B·x

Where:
- **A** (curl-curl stiffness matrix): Symmetric sparse matrix from Nédélec edge element discretization of the curl-curl operator.
- **B** (mass matrix): Symmetric semi-positive-definite sparse matrix from the L² inner product weighted by material parameters (ε_r · μ_r).
- **λ** (eigenvalue): Related to angular frequency ω by λ = (ω/c)².
- **x** (eigenvector): Electric field distribution on free degrees of freedom.

## Frequency Computation

Given eigenvalue λ, the resonant angular frequency and frequency are:

    ω = c · sqrt(λ)
    f = ω / (2π) = c · sqrt(λ) / (2π)

Where c = 299,792,458 m/s (speed of light in vacuum).

## Reference Solver: Inverse Iteration with B-Orthogonal Deflation

The self-contained reference solver uses dense generalized inverse iteration:

1. Convert sparse COO matrices to dense format.
2. For each desired mode k:
   a. Generate random initial vector x₀.
   b. B-orthogonalize x₀ against previously found eigenvectors.
   c. Iterate: solve (A - σB)·y = B·x, normalize, deflate.
   d. Extract Rayleigh quotient as eigenvalue estimate.
3. Sort modes by ascending frequency.

**Characteristics:**
- No external dependencies (self-contained).
- O(n³) per mode — suitable for small reference meshes (ndof < 1000).
- Exact IEEE 754 double precision throughout.

## Production Solver: SLEPc

When compiled with `CAVITY_SOLVE_SLEPC`:

1. Assemble PETSc sparse matrices from COO data.
2. Configure EPS (Eigenvalue Problem Solver) for generalized Hermitian problem.
3. Request smallest-magnitude eigenvalues.
4. Extract eigenpairs and compute frequencies.

**Characteristics:**
- Scales to millions of DOFs.
- Uses Krylov-Schur or LOBPCG iteration.
- Requires PETSc + SLEPc installation.

## Mode Output Structure

Each computed mode contains:

| Field   | Type       | Description                              |
|---------|------------|------------------------------------------|
| `index` | integer    | Mode index (0-based, ascending frequency)|
| `omega` | float      | Angular frequency in rad/s               |
| `f`     | float      | Frequency in Hz                          |
| `field` | float[]    | Eigenvector values on free DOFs          |

## Matrix Storage Format (matrices.npz)

The input matrices are stored in NumPy compressed archive format:

- `A_i`, `A_j`, `A_v`: COO triplets for matrix A (row indices, column indices, values)
- `B_i`, `B_j`, `B_v`: COO triplets for matrix B (row indices, column indices, values)
- `ndof`: scalar — number of free degrees of freedom (matrix dimension)

## References

- Boffi, D., Brezzi, F., Fortin, M. "Mixed Finite Element Methods and Applications" (2013)
- Hernandez, V., Roman, J.E., Vidal, V. "SLEPc: A Scalable and Flexible Toolkit for the Solution of Eigenvalue Problems" (2005)
- Jin, J. "The Finite Element Method in Electromagnetics" (2014)
