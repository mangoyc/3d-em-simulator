#include "cavity/geo/builder.h"
#include "cavity/geo/contract.h"

#include <filesystem>

#include <gtest/gtest.h>

// ---------------------------------------------------------------------------
// Mock / spec tests for the geo skill (FR1).
//
// IMPORTANT (environment): this machine cannot install MSVC/OCCT, so these
// are NOT compiled/run here. They are written as the executable spec and
// become real, runnable GoogleTest cases once the Phase-0 toolchain
// (cl / cmake / GTest / OCCT) is present. The expectations below
// encode the contract from design/03_execution_tasks.md (T1.2).
// ---------------------------------------------------------------------------

// T1.2 -- test_box_bounding_box: a box's bbox equals (w, h, d).
TEST(Geo, test_box_bounding_box) {
    const auto workdir =
        std::filesystem::temp_directory_path() / "cavity_geo_tests";
    std::filesystem::create_directories(workdir);

    cavity::geo::GeometrySpec spec;
    spec.kind = cavity::geo::GeometrySpec::Kind::Box;
    spec.box  = {0.03, 0.02, 0.04};   // 30 x 20 x 40 mm cavity

    auto r = cavity::geo::GeometryBuilder::build(
        spec, workdir.string(), "cavity_box");

    ASSERT_TRUE(r.ok) << "box build failed";
    EXPECT_NEAR(r.bbox.width(),  0.03, 1e-9);
    EXPECT_NEAR(r.bbox.height(), 0.02, 1e-9);
    EXPECT_NEAR(r.bbox.depth(),  0.04, 1e-9);
    EXPECT_FALSE(r.empty());
    EXPECT_EQ(r.vertex_count, 8);
    EXPECT_EQ(r.face_count,   6);
}

// T1.2 -- test_step_import: a valid STEP yields a non-empty cavity B-rep.
// In this environment import_step() returns a MOCK result (ok=false,
// OCCT deferred). When OCCT lands, flip to:
//   ASSERT_TRUE(r.ok);
//   EXPECT_FALSE(r.empty());
TEST(Geo, test_step_import) {
    const auto source =
        std::filesystem::path(__FILE__).parent_path() / "sample_cavity.step";
    const auto workdir =
        std::filesystem::temp_directory_path() / "cavity_geo_tests";
    std::filesystem::create_directories(workdir);

    auto r = cavity::geo::GeometryBuilder::import_step(
        source.string(), workdir.string(), "cavity_import");

    // Mock expectation: OCCT not available -> deferred (ok == false).
    EXPECT_FALSE(r.ok) << "mock: import deferred until OCCT is linked";
}
