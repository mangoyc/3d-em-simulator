// bind_post.cpp - pybind11 bindings for cavity::post module.
// Exposes: post_process(), PostInput, PostResult, ModeReport

#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
#include "cavity/post/contract.h"
#include "exception_util.h"

namespace py = pybind11;
using namespace cavity::post;

PYBIND11_MODULE(post, m) {
    m.doc() = "cavity.post - Post-processing: Q factors, VTK/JSON export (pybind11 bridge)";

    register_cavity_exception_translators(m);

    // Ensure dependent modules' type casters are loaded
    py::module_::import("cavity.solve");
    py::module_::import("cavity.mesh_parse");
    py::module_::import("cavity.discretize");
    py::module_::import("cavity.material");

    // --- ModeReport ---
    py::class_<ModeReport>(m, "ModeReport")
        .def(py::init<>())
        .def_readwrite("index", &ModeReport::index)
        .def_readwrite("f", &ModeReport::f)
        .def_readwrite("Q_total", &ModeReport::Q_total)
        .def_readwrite("Q_conductor", &ModeReport::Q_conductor)
        .def_readwrite("Q_dielectric", &ModeReport::Q_dielectric)
        .def_readwrite("label", &ModeReport::label)
        .def("__repr__", [](const ModeReport& r) {
            return "ModeReport(index=" + std::to_string(r.index) +
                   ", f=" + std::to_string(r.f) +
                   ", Q=" + std::to_string(r.Q_total) +
                   ", label=" + r.label + ")";
        });

    // --- PostInput ---
    py::class_<PostInput>(m, "PostInput")
        .def(py::init<>())
        .def_readwrite("solve", &PostInput::solve)
        .def_readwrite("mesh", &PostInput::mesh)
        .def_readwrite("discretize", &PostInput::discretize)
        .def_readwrite("materials", &PostInput::materials)
        .def_readwrite("c", &PostInput::c);

    // --- PostResult ---
    py::class_<PostResult>(m, "PostResult")
        .def(py::init<>())
        .def_readwrite("ok", &PostResult::ok)
        .def_readwrite("modes", &PostResult::modes)
        .def_readwrite("vtk_path", &PostResult::vtk_path)
        .def_readwrite("json_path", &PostResult::json_path)
        .def_readwrite("error", &PostResult::error);

    // --- Free function ---
    m.def("post_process", &post_process,
          py::arg("input"), py::arg("out_dir"),
          "Compute per-mode Q and export field to VTK + JSON summary");
}
