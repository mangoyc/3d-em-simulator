#ifndef CAVITY_POST_CONTRACT_H
#define CAVITY_POST_CONTRACT_H

#include <vector>
#include <string>
#include "cavity/solve/contract.h"
#include "cavity/discretize/contract.h"
#include "cavity/mesh_parse/contract.h"
#include "cavity/material/contract.h"

namespace cavity {
namespace post {

struct ModeReport {
    int index = 0;
    double f = 0;
    double Q_total = 0;
    double Q_conductor = 0;
    double Q_dielectric = 0;
    std::string label;   // heuristic, e.g. "M0"
};

struct PostInput {
    solve::SolveResult solve;
    mesh_parse::Mesh mesh;
    discretize::DiscretizeResult discretize;
    material::MaterialLibrary materials;
    double c = 299792458.0;
};

struct PostResult {
    bool ok = false;
    std::vector<ModeReport> modes;
    std::string vtk_path;    // field export (fundamental mode)
    std::string json_path;   // summary
    std::string error;
};

// Compute per-mode Q (conductor wall loss + dielectric loss) and export
// the field to VTK + a JSON summary. Reference implementation is fully
// self-contained (uses the recomputed per-tet field, no extra deps).
PostResult post_process(const PostInput& in, const std::string& out_dir);

} // namespace post
} // namespace cavity

#endif // CAVITY_POST_CONTRACT_H
