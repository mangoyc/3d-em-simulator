// bind_solve.cpp - pybind11 bindings for cavity::solve module.
// Exposes: solve(), solve_reference(), SolveInput, SolveResult, Mode

#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
#include "cavity/solve/contract.h"
#include "cavity/common/matrix.h"
#include "exception_util.h"

namespace py = pybind11;
using namespace cavity::solve;
using cavity::common::CooMatrix;

PYBIND11_MODULE(solve, m) {
    m.doc() = "cavity.solve - Eigenvalue solver (pybind11 bridge)";

    register_cavity_exception_translators(m);

    // CooMatrix type is registered in cavity.discretize - import it
    py::module_::import("cavity.discretize");

    // --- Mode ---
    py::class_<Mode>(m, "Mode")
        .def(py::init<>())
        .def_readwrite("index", &Mode::index)
        .def_readwrite("omega", &Mode::omega)
        .def_readwrite("f", &Mode::f)
        .def_readwrite("field", &Mode::field)
        .def("__repr__", [](const Mode& mode) {
            return "Mode(index=" + std::to_string(mode.index) +
                   ", f=" + std::to_string(mode.f) + " Hz)";
        });

    // --- SolveInput ---
    py::class_<SolveInput>(m, "SolveInput")
        .def(py::init<>())
        .def_readwrite("A", &SolveInput::A)
        .def_readwrite("B", &SolveInput::B)
        .def_readwrite("ndof", &SolveInput::ndof)
        .def_readwrite("n_modes", &SolveInput::n_modes)
        .def_readwrite("c", &SolveInput::c);

    // --- SolveResult ---
    py::class_<SolveResult>(m, "SolveResult")
        .def(py::init<>())
        .def_readwrite("ok", &SolveResult::ok)
        .def_readwrite("modes", &SolveResult::modes)
        .def_readwrite("error", &SolveResult::error);

    // --- Free functions ---
    m.def("solve", &solve,
          py::arg("input"),
          "Solve generalized eigenproblem (uses SLEPc if available, else reference)");

    m.def("solve_reference", &solve_reference,
          py::arg("input"),
          "Solve using reference inverse-iteration solver (small meshes only)");
}
