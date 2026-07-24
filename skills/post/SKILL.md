---
name: "post"
description: "Post-processing - Q factors, field export to VTK and JSON summary"
version: "0.1.0"
allowed-tools:
  - Read
  - Write
metadata:
  author: "cavity-team"
  license: "BSD-3-Clause"
---

# Post Skill

Post-processing — computes per-mode Q factors (conductor wall loss + dielectric loss), exports the fundamental mode electric field to VTK format, and produces a JSON summary of all modes.

## Capabilities

- **Q factor computation**: Calculates total Q, conductor Q, and dielectric Q for each resonant mode.
- **VTK field export**: Writes the fundamental mode electric field distribution as a VTK unstructured grid file.
- **JSON summary**: Produces a structured summary of all modes with frequencies and Q factors.

## Input Parameters

The skill accepts a JSON input file with the following fields:

| Parameter        | Type    | Required | Default      | Description                              |
|------------------|---------|----------|--------------|------------------------------------------|
| `modes_path`     | string  | yes      | —            | Path to modes.json (solve output)        |
| `msh_path`       | string  | yes      | —            | Path to mesh.msh file                    |
| `matrices_path`  | string  | yes      | —            | Path to matrices.npz (discretize output) |
| `material_path`  | string  | yes      | —            | Path to material.json                    |
| `ndof`           | integer | yes      | —            | Number of free degrees of freedom        |
| `c`              | number  | no       | 299792458.0  | Speed of light in m/s                    |

### Example Input

```json
{
  "modes_path": "work/box_te101/modes.json",
  "msh_path": "work/box_te101/mesh.msh",
  "matrices_path": "work/box_te101/matrices.npz",
  "material_path": "work/box_te101/material.json",
  "ndof": 36,
  "c": 299792458.0
}
```

## Output Artifacts

| File                | Format | Description                                      |
|---------------------|--------|--------------------------------------------------|
| `field.vtk`         | VTK    | Fundamental mode electric field (unstructured grid) |
| `post_summary.json` | JSON   | Mode summary with frequencies and Q factors      |
| `post_status.json`  | JSON   | Execution status                                 |

### post_summary.json Structure

```json
{
  "modes": [
    {
      "index": 0,
      "f": 5000000000.0,
      "Q_total": 12500.0,
      "Q_conductor": 15000.0,
      "Q_dielectric": 75000.0,
      "label": "M0"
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
python scripts/run_post.py <input.json> <run_dir>
```

Where:
- `<input.json>` — path to the JSON input file conforming to the Post Input Contract
- `<run_dir>` — directory where output artifacts will be written

## Dependencies

- `cavity.post` pybind11 module (C++ post-processing core)
- `cavity.solve` pybind11 module (for Mode/SolveResult types)
- `cavity.mesh_parse` pybind11 module (for mesh parsing)
- `cavity.discretize` pybind11 module (for CooMatrix/DiscretizeResult types)
- `cavity.material` pybind11 module (for MaterialLibrary type)
- NumPy (for loading matrices.npz)
