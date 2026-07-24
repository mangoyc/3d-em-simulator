#include "cavity/orch/orch.h"
#include "cavity/orch/contract.h"

#include <iostream>
#include <string>

int main(int argc, char** argv) {
    if (argc < 3) {
        std::cerr << "usage: cavity-orch run <recipe.yaml> [--out DIR]\n";
        return 1;
    }
    if (std::string(argv[1]) != "run") {
        std::cerr << "unknown command '" << argv[1] << "'\n";
        return 1;
    }
    std::string recipe = argv[2];
    std::string out = "work";
    for (int i = 3; i < argc; ++i) {
        std::string a = argv[i];
        if (a == "--out" && i + 1 < argc) out = argv[++i];
    }

    auto cfg = cavity::orch::parse_recipe_file(recipe);
    cfg.out_dir = out;
    auto res = cavity::orch::Orchestrator().run(cfg);

    std::cout << (res.ok ? "OK" : "FAIL")
              << "  gate(TE101)=" << (res.gate_pass ? "PASS" : "FAIL") << "\n";
    if (!res.report_path.empty())
        std::cout << "report: " << res.report_path << "\n";
    return res.ok ? 0 : 1;
}
