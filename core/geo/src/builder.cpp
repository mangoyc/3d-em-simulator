#include "cavity/geo/builder.h"

#include <fstream>
#include <stdexcept>
#include <filesystem>

namespace cavity {
namespace geo {

namespace {

// Writes a minimal B-rep artifact (mock text format). The production
// version will call OpenCASCADE BRepTools::Write(...) to emit a native
// .brep; this placeholder keeps the contract (a file on disk +
// bounding box) satisfiable without OCCT in this environment.
std::string write_brep(const GeometrySpec&, const std::string& out_dir,
                       const std::string& name, const BoundingBox& bb) {
    std::string path = out_dir + "/" + name + ".brep";
    // u8path: the path comes from Python as UTF-8 (project dir may contain
    // non-ANSI chars such as Chinese); a narrow std::ofstream would fail.
    std::ofstream f(std::filesystem::u8path(path));
    if (!f) throw std::runtime_error("cannot write brep: " + path);
    f << "# cavity brep (mock format; OCCT native BRepTools later)\n";
    f << "bbox " << bb.min.x << " " << bb.min.y << " " << bb.min.z
      << " " << bb.max.x << " " << bb.max.y << " " << bb.max.z << "\n";
    return path;
}

} // namespace

GeometryResult GeometryBuilder::build(const GeometrySpec& spec,
                                       const std::string& out_dir,
                                       const std::string& name) {
    GeometryResult r;

    if (spec.kind == GeometrySpec::Kind::Box) {
        r.bbox.min = {0, 0, 0};
        r.bbox.max = {spec.box.w, spec.box.h, spec.box.d};
        r.vertex_count = 8;
        r.face_count   = 6;
        r.ok = !r.bbox.degenerate();
        if (r.ok) r.brep_path = write_brep(spec, out_dir, name, r.bbox);

    } else if (spec.kind == GeometrySpec::Kind::Cylinder) {
        const double r0 = spec.cylinder.r;
        r.bbox.min = {-r0, -r0, 0};
        r.bbox.max = { r0,  r0,  spec.cylinder.h};
        r.vertex_count = 0;   // lateral + 2 caps (mock: circles are faceted later)
        r.face_count   = 3;
        r.ok = !r.bbox.degenerate();
        if (r.ok) r.brep_path = write_brep(spec, out_dir, name, r.bbox);

    } else { // Step
        // MOCK: real implementation parses the file via OpenCASCADE
        // STEPControl_Reader and computes Bnd_Box. Deferred to an
        // OCCT-capable build environment.
        r.ok = false;
    }
    return r;
}

GeometryResult GeometryBuilder::import_step(const std::string& /*step_path*/,
                                           const std::string& /*out_dir*/,
                                           const std::string& /*name*/) {
    // MOCK: production uses OpenCASCADE STEPControl_Reader.
    // Without OCCT in this environment we return a deferred result.
    GeometryResult r;
    r.ok = false;
    return r;
}

} // namespace geo
} // namespace cavity
