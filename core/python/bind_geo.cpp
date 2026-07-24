// bind_geo.cpp - pybind11 bindings for cavity::geo module.
// Exposes: GeometryBuilder.build(), GeometrySpec, GeometryResult, Vec3, BoundingBox

#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
#include "cavity/geo/builder.h"
#include "cavity/geo/contract.h"
#include "exception_util.h"

namespace py = pybind11;
using namespace cavity::geo;

PYBIND11_MODULE(geo, m) {
    m.doc() = "cavity.geo - 3D cavity geometry builder (pybind11 bridge)";

    register_cavity_exception_translators(m);

    // --- Vec3 ---
    py::class_<Vec3>(m, "Vec3")
        .def(py::init<>())
        .def(py::init([](double x, double y, double z) {
            Vec3 v; v.x = x; v.y = y; v.z = z; return v;
        }), py::arg("x") = 0.0, py::arg("y") = 0.0, py::arg("z") = 0.0)
        .def_readwrite("x", &Vec3::x)
        .def_readwrite("y", &Vec3::y)
        .def_readwrite("z", &Vec3::z)
        .def("__repr__", [](const Vec3& v) {
            return "Vec3(" + std::to_string(v.x) + ", " +
                   std::to_string(v.y) + ", " + std::to_string(v.z) + ")";
        });

    // --- BoundingBox ---
    py::class_<BoundingBox>(m, "BoundingBox")
        .def(py::init<>())
        .def_readwrite("min", &BoundingBox::min)
        .def_readwrite("max", &BoundingBox::max)
        .def("width", &BoundingBox::width)
        .def("height", &BoundingBox::height)
        .def("depth", &BoundingBox::depth)
        .def("degenerate", &BoundingBox::degenerate);

    // --- BoxSpec ---
    py::class_<BoxSpec>(m, "BoxSpec")
        .def(py::init<>())
        .def(py::init([](double w, double h, double d) {
            BoxSpec s; s.w = w; s.h = h; s.d = d; return s;
        }), py::arg("w") = 0.0, py::arg("h") = 0.0, py::arg("d") = 0.0)
        .def_readwrite("w", &BoxSpec::w)
        .def_readwrite("h", &BoxSpec::h)
        .def_readwrite("d", &BoxSpec::d);

    // --- CylinderSpec ---
    py::class_<CylinderSpec>(m, "CylinderSpec")
        .def(py::init<>())
        .def(py::init([](double r, double h) {
            CylinderSpec s; s.r = r; s.h = h; return s;
        }), py::arg("r") = 0.0, py::arg("h") = 0.0)
        .def_readwrite("r", &CylinderSpec::r)
        .def_readwrite("h", &CylinderSpec::h);

    // --- StepSpec ---
    py::class_<StepSpec>(m, "StepSpec")
        .def(py::init<>())
        .def(py::init([](const std::string& path) {
            StepSpec s; s.path = path; return s;
        }), py::arg("path") = "")
        .def_readwrite("path", &StepSpec::path);

    // --- GeometrySpec::Kind enum ---
    py::enum_<GeometrySpec::Kind>(m, "GeometryKind")
        .value("Box", GeometrySpec::Kind::Box)
        .value("Cylinder", GeometrySpec::Kind::Cylinder)
        .value("Step", GeometrySpec::Kind::Step)
        .export_values();

    // --- GeometrySpec ---
    py::class_<GeometrySpec>(m, "GeometrySpec")
        .def(py::init<>())
        .def_readwrite("kind", &GeometrySpec::kind)
        .def_readwrite("box", &GeometrySpec::box)
        .def_readwrite("cylinder", &GeometrySpec::cylinder)
        .def_readwrite("step", &GeometrySpec::step);

    // --- GeometryResult ---
    py::class_<GeometryResult>(m, "GeometryResult")
        .def(py::init<>())
        .def_readwrite("ok", &GeometryResult::ok)
        .def_readwrite("brep_path", &GeometryResult::brep_path)
        .def_readwrite("error", &GeometryResult::error)
        .def_readwrite("bbox", &GeometryResult::bbox)
        .def_readwrite("vertex_count", &GeometryResult::vertex_count)
        .def_readwrite("face_count", &GeometryResult::face_count)
        .def("empty", &GeometryResult::empty);

    // --- GeometryBuilder ---
    py::class_<GeometryBuilder>(m, "GeometryBuilder")
        .def_static("build", &GeometryBuilder::build,
                    py::arg("spec"), py::arg("out_dir"), py::arg("name"),
                    "Build geometry from spec, write .brep to out_dir/name.brep")
        .def_static("import_step", &GeometryBuilder::import_step,
                    py::arg("step_path"), py::arg("out_dir"), py::arg("name"),
                    "Import a STEP/IGES file as geometry");
}
