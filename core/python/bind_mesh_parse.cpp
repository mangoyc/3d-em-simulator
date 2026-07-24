// bind_mesh_parse.cpp - pybind11 bindings for cavity::mesh_parse module.
// Exposes: MeshParser.parse(), generate_box_mesh(), Mesh, MeshParseResult, BoxMeshSpec

#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
#include "cavity/mesh_parse/parser.h"
#include "cavity/mesh_parse/box_mesh.h"
#include "cavity/mesh_parse/contract.h"
#include "exception_util.h"

namespace py = pybind11;
using namespace cavity::mesh_parse;

PYBIND11_MODULE(mesh_parse, m) {
    m.doc() = "cavity.mesh_parse - Mesh parser and reference box mesher (pybind11 bridge)";

    register_cavity_exception_translators(m);

    // --- Vec3 (mesh_parse uses common::Vec3 aliased as mesh_parse::Vec3) ---
    py::class_<Vec3>(m, "Vec3")
        .def(py::init<>())
        .def(py::init([](double x, double y, double z) {
            Vec3 v; v.x = x; v.y = y; v.z = z; return v;
        }), py::arg("x") = 0.0, py::arg("y") = 0.0, py::arg("z") = 0.0)
        .def_readwrite("x", &Vec3::x)
        .def_readwrite("y", &Vec3::y)
        .def_readwrite("z", &Vec3::z);

    // --- Mesh ---
    py::class_<Mesh>(m, "Mesh")
        .def(py::init<>())
        .def_readwrite("nodes", &Mesh::nodes)
        .def_readwrite("tets", &Mesh::tets)
        .def_readwrite("edges", &Mesh::edges)
        .def_readwrite("edge_nodes", &Mesh::edge_nodes)
        .def_readwrite("edge_tets", &Mesh::edge_tets);

    // --- MeshParseResult ---
    py::class_<MeshParseResult>(m, "MeshParseResult")
        .def(py::init<>())
        .def_readwrite("ok", &MeshParseResult::ok)
        .def_readwrite("mesh", &MeshParseResult::mesh)
        .def_readwrite("error", &MeshParseResult::error);

    // --- BoxMeshSpec ---
    py::class_<BoxMeshSpec>(m, "BoxMeshSpec")
        .def(py::init<>())
        .def(py::init([](double w, double h, double d, int nx, int ny, int nz) {
            BoxMeshSpec s; s.w = w; s.h = h; s.d = d;
            s.nx = nx; s.ny = ny; s.nz = nz; return s;
        }), py::arg("w") = 0.0, py::arg("h") = 0.0, py::arg("d") = 0.0,
            py::arg("nx") = 2, py::arg("ny") = 2, py::arg("nz") = 2)
        .def_readwrite("w", &BoxMeshSpec::w)
        .def_readwrite("h", &BoxMeshSpec::h)
        .def_readwrite("d", &BoxMeshSpec::d)
        .def_readwrite("nx", &BoxMeshSpec::nx)
        .def_readwrite("ny", &BoxMeshSpec::ny)
        .def_readwrite("nz", &BoxMeshSpec::nz);

    // --- MeshParser ---
    py::class_<MeshParser>(m, "MeshParser")
        .def_static("parse", &MeshParser::parse,
                    py::arg("msh_path"),
                    "Parse a .msh file (MSH ASCII 2.2/4) into a Mesh");

    // --- Free function ---
    m.def("generate_box_mesh", &generate_box_mesh,
          py::arg("spec"),
          "Generate a structured box mesh (reference, no gmsh dependency)");
}
