# Post-Processing Reference

## Overview

The post skill computes per-mode quality factors (Q) and exports the electric field for visualization. It takes the combined output of the solve, mesh, discretize, and material skills and produces a VTK field export and JSON summary.

## Data Structures

### PostInput

Aggregates all upstream results needed for post-processing:

| Field         | Type              | Source Skill | Description                              |
|---------------|-------------------|--------------|------------------------------------------|
| `solve`       | SolveResult       | solve        | Computed eigenmodes (frequencies + fields)|
| `mesh`        | Mesh              | mesh         | Tetrahedral mesh (nodes, tets, edges)    |
| `discretize`  | DiscretizeResult  | discretize   | Assembled matrices + DOF mapping         |
| `materials`   | MaterialLibrary   | material     | Material properties per region           |
| `c`           | double            | parameter    | Speed of light (default 299792458.0 m/s) |

### PostResult

Output of the post-processing computation:

| Field       | Type            | Description                                      |
|-------------|-----------------|--------------------------------------------------|
| `ok`        | bool            | Whether post-processing succeeded                |
| `modes`     | ModeReport[]    | Per-mode Q factors and metadata                  |
| `vtk_path`  | string          | Path to exported VTK field file                  |
| `json_path` | string          | Path to JSON summary file                        |
| `error`     | string          | Error description (empty on success)             |

### ModeReport

Per-mode analysis result:

| Field           | Type   | Description                                      |
|-----------------|--------|--------------------------------------------------|
| `index`         | int    | Mode index (0-based, ascending frequency)        |
| `f`             | double | Resonant frequency in Hz                         |
| `Q_total`       | double | Total quality factor (combined losses)           |
| `Q_conductor`   | double | Q factor from conductor wall losses              |
| `Q_dielectric`  | double | Q factor from dielectric material losses         |
| `label`         | string | Heuristic mode label (e.g., "M0", "M1")         |

## Q Factor Computation

### Total Q Factor

The total Q factor combines conductor and dielectric losses:

    1/Q_total = 1/Q_conductor + 1/Q_dielectric

### Conductor Q (Wall Losses)

Computed from the surface current density on PEC walls:

    Q_conductor = ω · W_stored / P_conductor

Where:
- W_stored: Total stored electromagnetic energy in the cavity volume
- P_conductor: Power dissipated in conductor walls (surface resistance model)

### Dielectric Q (Volume Losses)

Computed from the dielectric loss tangent:

    Q_dielectric = 1 / tan(δ)

For lossless dielectrics (tan(δ) = 0), Q_dielectric → ∞ and does not contribute to total loss.

## VTK Export Format

The field export uses VTK Legacy Unstructured Grid format:

- **Points**: Mesh node coordinates (3D)
- **Cells**: Tetrahedral elements (cell type 10)
- **Point Data**: Electric field vector at each node (interpolated from edge DOFs)

The VTK file contains the fundamental mode (lowest frequency, index 0) field distribution.

## JSON Summary Format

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

## File Dependencies

| Input File       | Producer Skill | Format | Content                        |
|------------------|----------------|--------|--------------------------------|
| `modes.json`     | solve          | JSON   | Eigenmode frequencies + fields |
| `mesh.msh`       | mesh           | MSH    | Tetrahedral mesh               |
| `matrices.npz`   | discretize     | NPZ    | Sparse A, B matrices + DOF map |
| `material.json`  | material       | JSON   | Material properties            |

## References

- Pozar, D. "Microwave Engineering" (2012) — Q factor definitions
- Jin, J. "The Finite Element Method in Electromagnetics" (2014) — FEM post-processing
- Kitware, "VTK File Formats" — Legacy VTK unstructured grid specification
