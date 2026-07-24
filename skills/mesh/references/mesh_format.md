# Mesh Format Reference

## MSH File Format (Gmsh ASCII)

The mesh skill produces `.msh` files in **MSH ASCII 2.2** format (default) or
MSH 4.x when explicitly requested. The C++ parser (`cavity::mesh_parse::MeshParser`)
supports both versions.

### MSH 2.2 Structure

```
$MeshFormat
2.2 0 8
$EndMeshFormat
$Nodes
<num_nodes>
<node_id> <x> <y> <z>
...
$EndNodes
$Elements
<num_elements>
<elem_id> <elem_type> <num_tags> <tags...> <node_ids...>
...
$EndElements
```

**Element types relevant to this skill:**
- Type 4: 4-node tetrahedron (linear)
- Type 11: 10-node tetrahedron (quadratic, optional)

### MSH 4.x Structure

MSH 4.x uses entity-based blocks:

```
$MeshFormat
4.1 0 8
$EndMeshFormat
$Entities
...
$EndEntities
$Nodes
<numEntityBlocks> <numNodes> <minNodeTag> <maxNodeTag>
<entityDim> <entityTag> <parametric> <numNodesInBlock>
<nodeTag>
...
<x> <y> <z>
...
$EndNodes
$Elements
<numEntityBlocks> <numElements> <minElementTag> <maxElementTag>
<entityDim> <entityTag> <elementType> <numElementsInBlock>
<elementTag> <nodeTag> ...
...
$EndElements
```

## gmsh CLI Invocation

The mesh skill invokes gmsh exclusively through the command line interface.
No library linking occurs (GPL isolation).

### Command Template

```bash
gmsh <input.brep> -3 -format msh2 -o <output.msh>
```

### Key Flags

| Flag | Description |
|------|-------------|
| `-3` | Generate 3D mesh (tetrahedra) |
| `-format msh2` | Output in MSH 2.2 ASCII format |
| `-o <path>` | Output file path |
| `-clmin <val>` | Minimum characteristic length |
| `-clmax <val>` | Maximum characteristic length |
| `-algo <name>` | Meshing algorithm (Delaunay, Frontal, etc.) |

### Process Boundary

- gmsh runs as a child process with 60-second timeout
- Communication: `.brep` file → gmsh process → `.msh` file
- Exit code 0 indicates success
- Non-zero exit triggers fallback to reference box mesher
- stderr output is captured for diagnostic purposes

## BoxMeshSpec (Fallback Generator)

When gmsh is unavailable, the reference box mesher generates a structured
tetrahedral mesh from parametric dimensions.

### Parameters

| Parameter | Type | Constraints | Description |
|-----------|------|-------------|-------------|
| `w` | double | > 0 | Box width in meters (X dimension) |
| `h` | double | > 0 | Box height in meters (Y dimension) |
| `d` | double | > 0 | Box depth in meters (Z dimension) |
| `nx` | int | >= 1 | Number of cells along X axis |
| `ny` | int | >= 1 | Number of cells along Y axis |
| `nz` | int | >= 1 | Number of cells along Z axis |

### Algorithm

1. Generate `(nx+1) × (ny+1) × (nz+1)` grid nodes
2. Divide each hexahedral cell into 6 tetrahedra
3. Total nodes: `(nx+1)(ny+1)(nz+1)`
4. Total tetrahedra: `6 × nx × ny × nz`
5. Derive unique edge table from tetrahedral connectivity

### C++ API

```cpp
namespace cavity::mesh_parse {
    struct BoxMeshSpec {
        double w = 0, h = 0, d = 0;  // box dimensions (meters)
        int nx = 2, ny = 2, nz = 2;   // cells per axis
    };

    Mesh generate_box_mesh(const BoxMeshSpec& spec);
}
```

## Output Mesh Structure

The parsed mesh (whether from gmsh or box fallback) conforms to the same
C++ `Mesh` structure:

```cpp
struct Mesh {
    std::vector<Vec3> nodes;              // 3D coordinates, 0-based
    std::vector<std::array<int, 4>> tets; // Tetrahedral connectivity, 0-based node indices
    std::vector<std::array<int, 2>> edges; // Unique edges (a < b)
    std::vector<int> edge_nodes;           // Flat: edge e → (edge_nodes[2e], edge_nodes[2e+1])
    std::vector<int> edge_tets;            // Flat: tet t → its 6 global edge IDs
};
```

### Fields

| Field | Description |
|-------|-------------|
| `nodes` | Array of 3D points (x, y, z) as `Vec3` |
| `tets` | Array of 4-tuples referencing node indices |
| `edges` | Unique edge pairs, sorted so `a < b` |
| `edge_nodes` | Flat array mapping edge index to its two node indices |
| `edge_tets` | Flat array mapping each tet to its 6 global edge IDs |

## mesh_meta.json Format

After mesh generation and parsing, the skill writes a metadata file:

```json
{
  "node_count": 27,
  "tet_count": 48,
  "edge_count": 98,
  "source": "gmsh" | "box_fallback",
  "format_version": "msh2.2"
}
```

### Fields

| Field | Type | Description |
|-------|------|-------------|
| `node_count` | integer | Number of mesh nodes |
| `tet_count` | integer | Number of tetrahedra |
| `edge_count` | integer | Number of unique edges |
| `source` | string | "gmsh" or "box_fallback" indicating generation method |
| `format_version` | string | MSH format version used |
