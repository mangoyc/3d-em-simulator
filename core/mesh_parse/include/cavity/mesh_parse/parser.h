#ifndef CAVITY_MESH_PARSE_PARSER_H
#define CAVITY_MESH_PARSE_PARSER_H

#include "cavity/mesh_parse/contract.h"
#include <string>

namespace cavity {
namespace mesh_parse {

// Self-contained .msh (MSH ASCII 2.2/4) parser.
// Does NOT link libgmsh (GPL isolation, NFR4). Reads $Nodes
// and $Elements, keeps tetrahedron (type 4) connectivity, and derives
// the unique edge table + per-tet edge map used by discretize.
class MeshParser {
public:
    static MeshParseResult parse(const std::string& msh_path);
};

} // namespace mesh_parse
} // namespace cavity

#endif // CAVITY_MESH_PARSE_PARSER_H
