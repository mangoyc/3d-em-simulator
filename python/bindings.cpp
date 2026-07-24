#include <pybind11/pybind11.h>
#include "cavity/orch/orch.h"
#include "cavity/orch/contract.h"

namespace py = pybind11;

PYBIND11_MODULE(_compat, m) {
    m.doc() = "3D cavity eigenmode FEM solver - legacy compatibility module";
    m.def("run_recipe", [](const std::string& path, const std::string& out) {
        auto cfg = cavity::orch::parse_recipe_file(path);
        cfg.out_dir = out;
        auto res = cavity::orch::Orchestrator().run(cfg);
        return res.ok;
    }, py::arg("path"), py::arg("out") = "work",
       "Run a recipe end-to-end. Returns true if the pipeline succeeded.");
}
