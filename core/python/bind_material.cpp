// bind_material.cpp - pybind11 bindings for cavity::material module.
// Exposes: MaterialBuilder, Material, MaterialLibrary, MaterialLibResult

#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
#include "cavity/material/builder.h"
#include "cavity/material/contract.h"
#include "exception_util.h"

namespace py = pybind11;
using namespace cavity::material;

PYBIND11_MODULE(material, m) {
    m.doc() = "cavity.material - Material library builder (pybind11 bridge)";

    register_cavity_exception_translators(m);

    // --- Material ---
    py::class_<Material>(m, "Material")
        .def(py::init<>())
        .def_readwrite("epsilon_r", &Material::epsilon_r)
        .def_readwrite("mu_r", &Material::mu_r)
        .def_readwrite("sigma", &Material::sigma)
        .def_readwrite("tandelta", &Material::tandelta)
        .def_readwrite("is_pec", &Material::is_pec)
        .def("__repr__", [](const Material& mat) {
            return "Material(eps_r=" + std::to_string(mat.epsilon_r) +
                   ", mu_r=" + std::to_string(mat.mu_r) +
                   ", sigma=" + std::to_string(mat.sigma) +
                   ", tandelta=" + std::to_string(mat.tandelta) +
                   ", is_pec=" + std::to_string(mat.is_pec) + ")";
        });

    // --- MaterialLibrary ---
    py::class_<MaterialLibrary>(m, "MaterialLibrary")
        .def(py::init<>())
        .def_readwrite("by_id", &MaterialLibrary::by_id)
        .def_readwrite("cavity_default", &MaterialLibrary::cavity_default)
        .def_readwrite("wall_default", &MaterialLibrary::wall_default);

    // --- MaterialLibResult ---
    py::class_<MaterialLibResult>(m, "MaterialLibResult")
        .def(py::init<>())
        .def_readwrite("ok", &MaterialLibResult::ok)
        .def_readwrite("lib", &MaterialLibResult::lib)
        .def_readwrite("error", &MaterialLibResult::error);

    // --- MaterialBuilder ---
    py::class_<MaterialBuilder>(m, "MaterialBuilder")
        .def_static("make_default_library", &MaterialBuilder::make_default_library,
                    "Create default material library (vacuum cavity + PEC walls)")
        .def_static("from_region_map", &MaterialBuilder::from_region_map,
                    py::arg("regions"),
                    "Build library from explicit region->material map")
        .def_static("query", &MaterialBuilder::query,
                    py::arg("lib"), py::arg("region_id"),
                    "Query material for a region id");
}
