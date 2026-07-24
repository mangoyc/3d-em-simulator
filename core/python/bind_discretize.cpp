// bind_discretize.cpp - pybind11 bindings for cavity::discretize module.
// Exposes: Discretizer.assemble(), DiscretizeInput, DiscretizeResult, CooMatrix

#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
#include "cavity/discretize/builder.h"
#include "cavity/discretize/contract.h"
#include "cavity/common/matrix.h"
#include "cavity/mesh_parse/contract.h"
#include "cavity/material/contract.h"
#include "exception_util.h"

namespace py = pybind11;
using namespace cavity::discretize;
using cavity::common::CooMatrix;
using cavity::mesh_parse::Mesh;
using cavity::material::MaterialLibrary;

PYBIND11_MODULE(discretize, m) {
    m.doc() = "cavity.discretize - FEM matrix assembly (pybind11 bridge)";

    register_cavity_exception_translators(m);

    // Ensure dependent modules' type casters are loaded
    py::module_::import("cavity.mesh_parse");
    py::module_::import("cavity.material");

    // --- CooMatrix ---
    py::class_<CooMatrix>(m, "CooMatrix")
        .def(py::init<>())
        .def_readwrite("rows", &CooMatrix::rows)
        .def_readwrite("cols", &CooMatrix::cols)
        .def_readwrite("i", &CooMatrix::i)
        .def_readwrite("j", &CooMatrix::j)
        .def_readwrite("v", &CooMatrix::v)
        .def("add", &CooMatrix::add,
             py::arg("r"), py::arg("c"), py::arg("val"));

    // --- DiscretizeInput ---
    py::class_<DiscretizeInput>(m, "DiscretizeInput")
        .def(py::init<>())
        .def_readwrite("mesh", &DiscretizeInput::mesh)
        .def_readwrite("materials", &DiscretizeInput::materials)
        .def_readwrite("pec_walls", &DiscretizeInput::pec_walls)
        .def_readwrite("region_of_tet_default", &DiscretizeInput::region_of_tet_default);

    // --- DiscretizeResult ---
    py::class_<DiscretizeResult>(m, "DiscretizeResult")
        .def(py::init<>())
        .def_readwrite("ok", &DiscretizeResult::ok)
        .def_readwrite("A", &DiscretizeResult::A)
        .def_readwrite("B", &DiscretizeResult::B)
        .def_readwrite("ndof", &DiscretizeResult::ndof)
        .def_readwrite("free_dof", &DiscretizeResult::free_dof)
        .def_readwrite("error", &DiscretizeResult::error)
        .def("empty", &DiscretizeResult::empty);

    // --- Discretizer ---
    py::class_<Discretizer>(m, "Discretizer")
        .def(py::init<>())
        .def("assemble", &Discretizer::assemble,
             py::arg("input"),
             "Assemble FEM matrices A (curl-curl) and B (mass) from mesh + materials");

    // --- Free function: to_dense ---
    m.def("to_dense", [](const CooMatrix& A, const CooMatrix& B, int n) {
        cavity::common::DenseMatrix Ad, Bd;
        to_dense(A, B, n, Ad, Bd);
        return std::make_pair(Ad.a, Bd.a);
    }, py::arg("A"), py::arg("B"), py::arg("n"),
       "Convert sparse A, B to dense row-major vectors (small meshes only)");
}
