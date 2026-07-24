#ifndef CAVITY_MATERIAL_BUILDER_H
#define CAVITY_MATERIAL_BUILDER_H

#include <vector>
#include <utility>
#include "cavity/material/contract.h"

namespace cavity {
namespace material {

// Builds material libraries (FR3). Region 0 is always the cavity default
// (vacuum); the wall default is PEC. Concrete region overrides can be
// supplied via a region->material map.
class MaterialBuilder {
public:
    // Defaults: index 0 = cavity (vacuum), wall = PEC.
    static MaterialLibrary make_default_library();

    // Build from an explicit region->material map (region 0 defaults to
    // vacuum if absent).
    static MaterialLibrary from_region_map(
        const std::vector<std::pair<int, Material>>& regions);

    // Query material for a region id (falls back to cavity default).
    static Material query(const MaterialLibrary& lib, int region_id);
};

} // namespace material
} // namespace cavity

#endif // CAVITY_MATERIAL_BUILDER_H
