#include "cavity/material/builder.h"

namespace cavity {
namespace material {

Material MaterialBuilder::query(const MaterialLibrary& lib, int region_id) {
    if (region_id >= 0 && region_id < (int)lib.by_id.size())
        return lib.by_id[(size_t)region_id];
    return lib.cavity_default;
}

MaterialLibrary MaterialBuilder::make_default_library() {
    MaterialLibrary lib;
    lib.cavity_default = Material{};        // vacuum (epsilon_r=mu_r=1, sigma=0)
    lib.wall_default   = Material{};
    lib.wall_default.is_pec = true;
    lib.wall_default.sigma = 5.8e7;      // copper-like (illustrative)
    lib.by_id.push_back(lib.cavity_default); // region 0 = cavity
    return lib;
}

MaterialLibrary MaterialBuilder::from_region_map(
        const std::vector<std::pair<int, Material>>& regions) {
    MaterialLibrary lib = make_default_library();
    for (const auto& kv : regions) {
        int id = kv.first;
        if (id < 0) continue;
        if ((int)lib.by_id.size() <= id)
            lib.by_id.resize((size_t)id + 1, lib.cavity_default);
        lib.by_id[(size_t)id] = kv.second;
    }
    return lib;
}

} // namespace material
} // namespace cavity
