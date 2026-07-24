#include "skills/adapters.h"

#include <fstream>
#include <sstream>
#include <cstdlib>
#include <algorithm>

namespace cavity {
namespace skills {

namespace {
std::string trim(const std::string& s) {
    size_t a = s.find_first_not_of(" \t\r\n");
    size_t b = s.find_last_not_of(" \t\r\n");
    if (a == std::string::npos) return "";
    return s.substr(a, b - a + 1);
}
} // namespace

mesh_parse::Mesh run_mesh(const mesh_parse::BoxMeshSpec& spec,
                          const std::string& gmsh_path,
                          const std::string& out_msh,
                          SkillStatus& status) {
    status.name = "mesh";
    status.ok = false;

    // --- production path: gmsh CLI (GPL boundary) ---
    if (!gmsh_path.empty()) {
        std::ifstream probe(gmsh_path);
        if (probe) {
            std::string geo = out_msh + ".geo";
            {
                std::ofstream g(geo);
                double cl = std::min({spec.w, spec.h, spec.d}) /
                           (double)std::max(1, std::min({spec.nx, spec.ny, spec.nz}));
                g << "Box(1) = {0, 0, 0, " << spec.w << ", " << spec.h
                  << ", " << spec.d << "};\n";
                g << "Mesh.CharacteristicLengthMax = " << cl << ";\n";
                g << "Mesh 3;\n";
            }
            std::string cmd = "\"" + gmsh_path + "\" \"" + geo +
                              "\" -3 -o \"" + out_msh + "\"";
            int rc = std::system(cmd.c_str());
            if (rc == 0) {
                auto pr = mesh_parse::MeshParser().parse(out_msh);
                if (pr.ok) {
                    status.ok = true;
                    status.artifact = out_msh;
                    return pr.mesh;
                }
                status.error = "gmsh ran but .msh parse failed";
            } else {
                status.error = "gmsh CLI returned " + std::to_string(rc) +
                              "; falling back to reference mesher";
            }
        } else {
            status.error = "gmsh not found at '" + gmsh_path +
                          "'; using reference box mesher";
        }
    } else {
        status.error = "no gmsh_path supplied; using reference box mesher";
    }

    // --- headless fallback: dependency-free reference box mesher ---
    auto m = mesh_parse::generate_box_mesh(spec);
    status.ok = true;
    status.artifact = "(reference box mesher)";
    return m;
}

} // namespace skills
} // namespace cavity
