#ifndef CAVITY_GEO_CONTRACT_H
#define CAVITY_GEO_CONTRACT_H

#include <string>
#include <vector>

namespace cavity {
namespace geo {

// 3D point (meters).
struct Vec3 { double x = 0, y = 0, z = 0; };

// Axis-aligned bounding box of a body.
struct BoundingBox {
    Vec3 min{};
    Vec3 max{};
    double width()  const { return max.x - min.x; }
    double height() const { return max.y - min.y; }
    double depth()  const { return max.z - min.z; }
    bool degenerate() const { return width() <= 0 || height() <= 0 || depth() <= 0; }
};

// Input specification (FR1): parametric box / cylinder, or STEP/IGES import.
struct BoxSpec      { double w = 0, h = 0, d = 0; };   // width, height, depth
struct CylinderSpec { double r = 0, h = 0; };           // radius, height (axis = z)
struct StepSpec     { std::string path; };                  // .step / .iges file

struct GeometrySpec {
    enum class Kind { Box, Cylinder, Step } kind = Kind::Box;
    BoxSpec      box;
    CylinderSpec  cylinder;
    StepSpec     step;
};

// Output artifact (FR1): opaque B-rep handle written to disk + bounding box.
// `brep_path` is consumed by the mesh skill (Phase 2, via gmsh CLI).
struct GeometryResult {
    bool        ok = false;
    std::string brep_path;   // written B-rep file
    std::string error;        // error message when !ok
    BoundingBox bbox;
    long        vertex_count = 0;   // filled by builder (sanity)
    long        face_count   = 0;
    bool empty() const { return !ok || bbox.degenerate(); }
};

} // namespace geo
} // namespace cavity

#endif // CAVITY_GEO_CONTRACT_H
