---
name: "discretize"
description: "FEM matrix assembly using Nedelec edge elements for electromagnetic eigenproblems"
version: "0.1.0"
allowed-tools:
  - Read
  - Write
metadata:
  author: "cavity-team"
  license: "BSD-3-Clause"
---

# Discretize Skill

FEM matrix assembly — assembles the generalized eigenproblem matrices A (curl-curl stiffness) and B (mass) using lowest-order Nedelec (Whitney 1-form) edge elements for electromagnetic cavity eigenproblems.

## Capabilities

- **Nedelec edge element assembly**: Assembles A x = λ B x where λ = ω² using lowest-order Whitney 1-form elements on tetrahedral meshes.
- **PEC boundary enforcement**: Removes degrees of freedom on boundary edges to enforce Perfect Electric Conductor wall conditions.
- **Sparse COO output**: Produces matrices in coordinate (COO) sparse format saved as numpy .npz for downstream solvers.
- **Material-aware mass matrix**: Scales mass matrix entries by ε_r · μ_r per region from the material library.

## Input Parameters

The skill accepts a JSON input file with the following fields:

| Parameter       | Type    | Required | Default | Description                                   |
|-----------------|---------|----------|---------|-----------------------------------------------|
| `msh_path`      | string  | yes      | —       | Path to .msh mesh file (MSH ASCII 2.2/4)     |
| `material_path` | string  | yes      | —       | Path to material.json library file            |
| `pec_walls`     | boolean | no       | true    | Enforce PEC (closed cavity) boundary conditions |
| `region_id`     | integer | no       | 0       | Default region id for all tetrahedra          |

### Example Input

```json
{
  "msh_path": "work/box_te101/mesh.msh",
  "material_path": "work/box_te101/material.json",
  "pec_walls": true,
  "region_id": 0
}
```

## Output Artifacts

| File                    | Format | Description                                      |
|-------------------------|--------|--------------------------------------------------|
| `matrices.npz`          | NPZ    | Sparse COO data: A_i, A_j, A_v, B_i, B_j, B_v, ndof |
| `discretize_meta.json`  | JSON   | DOF count and non-zero entry counts              |
| `discretize_status.json`| JSON   | Execution status with artifact list              |

### matrices.npz contents

- `A_i`, `A_j`, `A_v`: Row indices, column indices, values for curl-curl stiffness matrix A
- `B_i`, `B_j`, `B_v`: Row indices, column indices, values for mass matrix B
- `ndof`: Number of free (interior) edge degrees of freedom

### discretize_meta.json

```json
{
  "ndof": 42,
  "a_nnz": 312,
  "b_nnz": 312
}
```

## Mathematical Properties

- **A is symmetric**: ‖A − Aᵀ‖_F / ‖A‖_F < 1×10⁻¹²
- **B is symmetric**: ‖B − Bᵀ‖_F / ‖B‖_F < 1×10⁻¹²
- **B is semi-positive-definite**: minimum eigenvalue ≥ −1×10⁻¹²

## How to Run

```bash
python scripts/run_discretize.py <input.json> <run_dir>
```

Where:
- `<input.json>` — path to the JSON input file conforming to the input contract
- `<run_dir>` — directory where output artifacts will be written

## Dependencies

- `cavity.discretize` pybind11 module (C++ FEM assembly core)
- `cavity.mesh_parse` pybind11 module (mesh parsing)
- `cavity.material` pybind11 module (material library)
- numpy (for .npz output)
