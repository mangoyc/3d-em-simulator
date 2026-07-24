// bind_verify.cpp - pybind11 bindings for cavity::verify module.
// Exposes: verify(), rectangular_analytic_f(), VerifyInput, VerifyResult,
//          BenchmarkSpec, ModeCheck

#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
#include "cavity/verify/contract.h"
#include "exception_util.h"

namespace py = pybind11;
using namespace cavity::verify;

PYBIND11_MODULE(verify, m) {
    m.doc() = "cavity.verify - Analytic benchmark verification (pybind11 bridge)";

    register_cavity_exception_translators(m);

    // Ensure dependent module's type casters are loaded
    py::module_::import("cavity.post");

    // --- BenchmarkSpec ---
    py::class_<BenchmarkSpec>(m, "BenchmarkSpec")
        .def(py::init<>())
        .def_readwrite("name", &BenchmarkSpec::name)
        .def_readwrite("mode", &BenchmarkSpec::mode)
        .def_readwrite("a", &BenchmarkSpec::a)
        .def_readwrite("b", &BenchmarkSpec::b)
        .def_readwrite("d", &BenchmarkSpec::d)
        .def_readwrite("c", &BenchmarkSpec::c);

    // --- VerifyInput ---
    py::class_<VerifyInput>(m, "VerifyInput")
        .def(py::init<>())
        .def_readwrite("post", &VerifyInput::post)
        .def_readwrite("benchmark", &VerifyInput::benchmark)
        .def_readwrite("tol_pct", &VerifyInput::tol_pct);

    // --- ModeCheck ---
    py::class_<ModeCheck>(m, "ModeCheck")
        .def(py::init<>())
        .def_readwrite("index", &ModeCheck::index)
        .def_readwrite("f_computed", &ModeCheck::f_computed)
        .def_readwrite("f_analytic", &ModeCheck::f_analytic)
        .def_readwrite("error_pct", &ModeCheck::error_pct)
        .def_readwrite("pass_", &ModeCheck::pass)
        .def("__repr__", [](const ModeCheck& c) {
            return "ModeCheck(index=" + std::to_string(c.index) +
                   ", f_computed=" + std::to_string(c.f_computed) +
                   ", f_analytic=" + std::to_string(c.f_analytic) +
                   ", error_pct=" + std::to_string(c.error_pct) +
                   ", pass=" + std::to_string(c.pass) + ")";
        });

    // --- VerifyResult ---
    py::class_<VerifyResult>(m, "VerifyResult")
        .def(py::init<>())
        .def_readwrite("ok", &VerifyResult::ok)
        .def_readwrite("gate_pass", &VerifyResult::gate_pass)
        .def_readwrite("checks", &VerifyResult::checks)
        .def_readwrite("report_path", &VerifyResult::report_path)
        .def_readwrite("error", &VerifyResult::error);

    // --- Free functions ---
    m.def("verify", &verify,
          py::arg("input"), py::arg("out_dir"),
          "Compare computed modes against benchmark and emit report");

    m.def("rectangular_analytic_f", &rectangular_analytic_f,
          py::arg("mode"), py::arg("a"), py::arg("b"), py::arg("d"),
          py::arg("c") = 299792458.0,
          "Analytic rectangular cavity resonant frequency: f = (c/2)*sqrt((m/a)^2 + (n/b)^2 + (p/d)^2)");
}
