# Mesh Skill Expected Output

## Input: fixture_box_fallback.json

Uses the fallback box mesh generator (gmsh disabled) for a 30mm × 20mm × 40mm box
with 2×2×2 element divisions.

## Expected Output Files

### mesh.msh
- Type: Gmsh MSH 2.2 ASCII format
- Content: Valid tetrahedral mesh
- Sections: `$MeshFormat`, `$Nodes`, `$Elements`, `$EndElements`
- Element type: 4 (tetrahedron, 4 nodes per element)
- Node coordinates: 3D floating point (x, y, z)

### mesh_meta.json
- Fields:
  - `node_count`: integer >= 1 (number of mesh nodes)
  - `tet_count`: integer >= 1 (number of tetrahedra)
  - `edge_count`: integer >= 1 (number of unique edges)
  - `source`: `"box_fallback"` (string, indicates fallback was used)
  - `format_version`: `"msh2.2"` (string)

### mesh_status.json
- Fields:
  - `result`: `"success"` (string, enum: "success" | "failed")
  - `artifacts`: `["mesh.msh", "mesh_meta.json"]` (array of strings)
  - `elapsed_s`: positive number (float, >= 0)

## Contract Validation

- Process exit code: 0
- Output directory contains: `mesh.msh`, `mesh_meta.json`, `mesh_status.json`
- `mesh_status.json` → `result == "success"`
- `mesh.msh` → valid MSH 2.2 format, non-empty
- `mesh_meta.json` → `node_count > 0`, `tet_count > 0`, `edge_count > 0`
