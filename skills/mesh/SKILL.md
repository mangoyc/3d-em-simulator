---
name: "mesh"
description: "Tetrahedral mesh generator - gmsh CLI with reference box fallback"
version: "0.1.0"
allowed-tools:
  - Read
  - Write
  - Bash
metadata:
  author: "cavity-team"
  license: "BSD-3-Clause"
---

# Mesh Skill

Tetrahedral mesh generation for 3D cavity electromagnetic simulation.

## Overview

The mesh skill generates tetrahedral meshes from B-rep geometry files. It supports
two execution paths:

1. **gmsh CLI (production path)**: Invokes the gmsh executable as a subprocess to
   generate high-quality tetrahedral meshes from `.brep` geometry files.
2. **Reference box fallback**: When gmsh is unavailable (not in PATH or execution
   failure), falls back to the built-in structured box mesher exposed via pybind11.

## GPL Isolation Boundary

gmsh is licensed under the GPL. To maintain BSD-3-Clause compatibility for the core
simulation system:

- gmsh is invoked **only** as a CLI subprocess (Bash tool)
- No `#include` of gmsh headers anywhere in the codebase
- No linking against `libgmsh`
- Communication occurs exclusively via files (`.geo` input, `.msh` output) and
  process exit codes
- The `.msh` file parser resides in the C++ core (`cavity.mesh_parse`) and does NOT
  depend on gmsh libraries

This subprocess boundary is the GPL isolation mechanism defined in NFR4.

## Input

The mesh skill reads a JSON input file (`input_mesh.json`) with the following fields:

| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `brep_path` | string | yes | — | Path to input .brep geometry file |
| `nx` | integer | no | 2 | Mesh cells per X axis (fallback only) |
| `ny` | integer | no | 2 | Mesh cells per Y axis (fallback only) |
| `nz` | integer | no | 2 | Mesh cells per Z axis (fallback only) |
| `use_gmsh` | boolean | no | true | Whether to attempt gmsh first |
| `geo_w` | number | no | — | Box width in meters (fallback) |
| `geo_h` | number | no | — | Box height in meters (fallback) |
| `geo_d` | number | no | — | Box depth in meters (fallback) |

## Output

- `mesh.msh` — Tetrahedral mesh file (MSH ASCII format)
- `mesh_meta.json` — Mesh metadata (node count, tet count, edge count)
- `mesh_status.json` — Execution status

## Execution Flow

```
1. Read input_mesh.json from run_dir
2. Validate input against mesh input contract schema
3. IF use_gmsh AND gmsh found in PATH:
     a. Invoke: gmsh <brep_path> -3 -format msh2 -o <run_dir>/mesh.msh
     b. Timeout: 60 seconds (SIGTERM on expiry)
     c. IF gmsh exits non-zero → go to step 4
   ELSE:
4. Fallback: call cavity.mesh_parse.generate_box_mesh(BoxMeshSpec)
     - Requires geo_w, geo_h, geo_d and nx, ny, nz
     - Writes structured box mesh to mesh.msh
5. Parse mesh.msh via cavity.mesh_parse.MeshParser.parse()
6. Write mesh_meta.json (node_count, tet_count, edge_count)
7. Write mesh_status.json
```

## gmsh Subprocess Details

- **Command**: `gmsh <brep_path> -3 -format msh2 -o <output_path>`
- **Timeout**: 60 seconds — subprocess is terminated if it exceeds this limit
- **Exit code 0**: Success, `.msh` file is ready
- **Non-zero exit**: Failure, triggers fallback to reference box mesher
- **Binary not found**: `FileNotFoundError` caught, triggers fallback

## Fallback: Reference Box Mesher

When gmsh is unavailable, the skill uses `cavity.mesh_parse.generate_box_mesh()`:

- Produces a closed brick subdivided into `nx × ny × nz` cells
- Each cell is split into 6 tetrahedra
- Output contract is identical to the gmsh production path
- The `discretize` skill consumes it transparently

## Dependencies

- **Upstream**: `geo` skill (produces `.brep` geometry)
- **Downstream**: `discretize` skill (consumes `.msh` mesh)
- **System**: gmsh CLI (optional, GPL, subprocess only)
- **Python**: `cavity.mesh_parse` (pybind11 bridge to C++ core)
