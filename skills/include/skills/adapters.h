#ifndef CAVITY_SKILLS_ADAPTERS_H
#define CAVITY_SKILLS_ADAPTERS_H

#include <string>
#include "cavity/mesh_parse/contract.h"
#include "cavity/mesh_parse/box_mesh.h"
#include "cavity/mesh_parse/parser.h"

namespace cavity {
namespace skills {

// Status reported by a skill execution step.
struct SkillStatus {
    std::string name;
    bool ok = false;
    std::string artifact;   // produced file / note
    std::string error;
};

// GPL-boundary mesh adapter.
//   Production path: invoke the gmsh CLI (gmsh_path) on a generated
//   .geo -> .msh, then parse with the self-contained .msh reader
//   (core never links libgmsh). This keeps the GPL component strictly
//   behind the process boundary (NFR4).
//   Headless fallback: if gmsh is unavailable, generate the equivalent
//   structured box mesh with the dependency-free reference mesher.
mesh_parse::Mesh run_mesh(const mesh_parse::BoxMeshSpec& spec,
                          const std::string& gmsh_path,
                          const std::string& out_msh,
                          SkillStatus& status);

} // namespace skills
} // namespace cavity

#endif // CAVITY_SKILLS_ADAPTERS_H
