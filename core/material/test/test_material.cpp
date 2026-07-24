#include "cavity/material/builder.h"
#include <gtest/gtest.h>

namespace cavity {
namespace material {

TEST(MaterialTest, VacuumDefaults) {
    auto lib = MaterialBuilder::make_default_library();
    EXPECT_DOUBLE_EQ(lib.cavity_default.epsilon_r, 1.0);
    EXPECT_DOUBLE_EQ(lib.cavity_default.mu_r, 1.0);
    EXPECT_DOUBLE_EQ(lib.cavity_default.sigma, 0.0);
    EXPECT_FALSE(lib.cavity_default.is_pec);
}

TEST(MaterialTest, PecWall) {
    auto lib = MaterialBuilder::make_default_library();
    EXPECT_TRUE(lib.wall_default.is_pec);
}

TEST(MaterialTest, RegionQueryFallback) {
    auto lib = MaterialBuilder::make_default_library();
    Material m = MaterialBuilder::query(lib, 99); // missing -> vacuum
    EXPECT_DOUBLE_EQ(m.epsilon_r, 1.0);
    EXPECT_FALSE(m.is_pec);
}

TEST(MaterialTest, RegionMapOverride) {
    std::vector<std::pair<int, Material>> regions;
    Material die{2.2, 1.0, 0.0, 0.0005, false};
    regions.push_back({1, die});
    auto lib = MaterialBuilder::from_region_map(regions);
    Material q = MaterialBuilder::query(lib, 1);
    EXPECT_DOUBLE_EQ(q.epsilon_r, 2.2);
    EXPECT_DOUBLE_EQ(q.tandelta, 0.0005);
}

} // namespace material
} // namespace cavity
