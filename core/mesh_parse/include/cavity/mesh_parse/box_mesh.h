#ifndef CAVITY_MESH_PARSE_BOX_MESH_H
#define CAVITY_MESH_PARSE_BOX_MESH_H

#include "cavity/mesh_parse/contract.h"

namespace cavity {
namespace mesh_parse {

// Reference, dependency-free structured box mesher (no gmsh needed).
// Produces a closed brick subdivided into nx*ny*nz cells, each split
// into 6 tetrahedra. Used as the headless fallback when the gmsh CLI
// (GPL boundary) is unavailable. Output schema is identical to the
// .msh parser so the discretize skill consumes it transparently.
struct BoxMeshSpec {
    double w = 0, h = 0, d = 0;   // box dimensions (meters)
    int nx = 2, ny = 2, nz = 2;    // cells per axis
};

Mesh generate_box_mesh(const BoxMeshSpec& spec);

} // namespace mesh_parse
} // namespace cavity

#endif // CAVITY_MESH_PARSE_BOX_MESH_H
