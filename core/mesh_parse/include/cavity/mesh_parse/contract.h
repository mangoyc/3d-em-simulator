#ifndef CAVITY_MESH_PARSE_CONTRACT_H
#define CAVITY_MESH_PARSE_CONTRACT_H

#include <string>
#include <vector>
#include <array>
#include "cavity/common/types.h"

namespace cavity {
namespace mesh_parse {

using Vec3 = common::Vec3;

// Mesh parsed from a gmsh .msh file (produced by the mesh skill
// via the gmsh CLI - GPL isolation, NFR4). Self-contained:
// this parser does NOT link libgmsh.
struct Mesh {
    std::vector<Vec3> nodes;                 // 0-based
    std::vector<std::array<int, 4>> tets; // 0-based node indices
    std::vector<std::array<int, 2>> edges;   // unique edges (a < b)
    std::vector<int> edge_nodes;  // flat: edge e -> (edge_nodes[2e], edge_nodes[2e+1])
    std::vector<int> edge_tets;   // flat: tet t -> its 6 global edge ids
};

struct MeshParseResult {
    bool ok = false;
    Mesh mesh;
    std::string error;
};

} // namespace mesh_parse
} // namespace cavity

#endif // CAVITY_MESH_PARSE_CONTRACT_H
