#ifndef CAVITY_ORCH_CONTRACT_H
#define CAVITY_ORCH_CONTRACT_H

#include <string>
#include <vector>
#include "skills/adapters.h"   // skills::SkillStatus

namespace cavity {
namespace orch {

struct RunConfig {
    std::string name;
    double geo_w = 0, geo_h = 0, geo_d = 0;
    std::string geo_type = "box";
    int mesh_nx = 2, mesh_ny = 2, mesh_nz = 2;
    int solve_n_modes = 6;
    std::string benchmark_name, benchmark_mode = "TE101";
    double bench_a = 0, bench_b = 0, bench_d = 0;
    double tol_pct = 0.1;
    std::string out_dir = "work";
};

struct OrchestratorResult {
    bool ok = false;
    bool gate_pass = false;      // acceptance gate (verify)
    std::vector<skills::SkillStatus> steps;
    std::string report_path;
};

// Minimal recipe parser: supports the inline-map YAML subset used by
// recipes/*.yaml, e.g.  geometry: { type: box, w: 0.03, ... }
RunConfig parse_recipe(const std::string& text);
RunConfig parse_recipe_file(const std::string& path);

// Topological order of the skill DAG (FR8).
std::vector<std::string> pipeline_order();

} // namespace orch
} // namespace cavity

#endif // CAVITY_ORCH_CONTRACT_H
