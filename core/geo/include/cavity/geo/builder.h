#ifndef CAVITY_GEO_BUILDER_H
#define CAVITY_GEO_BUILDER_H

#include "cavity/geo/contract.h"
#include <string>

namespace cavity {
namespace geo {

// GeometryBuilder (FR1).
//   build()      -> parametric box / cylinder  -> B-rep (.brep) + bounding box
//   import_step() -> read an existing STEP/IGES file -> B-rep + bbox
//
// NOTE on environment: this environment cannot install MSVC/OCCT, so the
// production implementation links OpenCASCADE (BRepPrimAPI_MakeBox,
// BRepPrimAPI_MakeCylinder, STEPControl_Reader, BRepTools::Write,
// Bnd_Box). The current sources provide an analytic, OCCT-free path for
// box/cylinder (bounding box + a mock .brep text artifact) and a MOCK
// step-import that defers to OCCT. Tests are written as GoogleTest specs
// but are NOT executed here (no toolchain) -- they become real once the
// Phase 0 dependencies are present.
class GeometryBuilder {
public:
    static GeometryResult build(const GeometrySpec& spec,
                              const std::string& out_dir,
                              const std::string& name);

    static GeometryResult import_step(const std::string& step_path,
                                   const std::string& out_dir,
                                   const std::string& name);
};

} // namespace geo
} // namespace cavity

#endif // CAVITY_GEO_BUILDER_H
