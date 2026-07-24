#include "cavity/orch/orch.h"
#include "cavity/orch/contract.h"
#include <gtest/gtest.h>

namespace cavity {
namespace orch {

static const char* kRecipe =
    "recipe: { name: test_box }\n"
    "geometry: { type: box, w: 0.03, h: 0.02, d: 0.04 }\n"
    "mesh: { nx: 2, ny: 1, nz: 1 }\n"
    "solve: { n_modes: 3 }\n"
    "verify: { benchmark: TE101_rectangular, mode: TE101, a: 0.03, b: 0.02, d: 0.04, tol_pct: 0.1 }\n";

TEST(OrchTest, ParseRecipe) {
    auto cfg = parse_recipe(kRecipe);
    EXPECT_EQ(cfg.name, "test_box");
    EXPECT_DOUBLE_EQ(cfg.geo_w, 0.03);
    EXPECT_DOUBLE_EQ(cfg.geo_d, 0.04);
    EXPECT_EQ(cfg.mesh_nx, 2);
    EXPECT_EQ(cfg.solve_n_modes, 3);
    EXPECT_EQ(cfg.benchmark_mode, "TE101");
    EXPECT_DOUBLE_EQ(cfg.bench_a, 0.03);
    EXPECT_DOUBLE_EQ(cfg.tol_pct, 0.1);
}

TEST(OrchTest, PipelineOrder) {
    auto order = pipeline_order();
    ASSERT_EQ(order.size(), 7u);
    EXPECT_EQ(order[0], "geo");
    EXPECT_EQ(order[1], "mesh");
    EXPECT_EQ(order[2], "material");
    EXPECT_EQ(order[3], "discretize");
    EXPECT_EQ(order[4], "solve");
    EXPECT_EQ(order[5], "post");
    EXPECT_EQ(order[6], "verify");
}

TEST(OrchTest, FullHeadlessRun) {
    auto cfg = parse_recipe(kRecipe);
    cfg.out_dir = "work_orch_test";
    auto res = Orchestrator().run(cfg);
    ASSERT_TRUE(res.ok) << "pipeline should run end-to-end (headless box mesh)";
    EXPECT_EQ(res.steps.size(), 7u);
    for (const auto& s : res.steps)
        EXPECT_TRUE(s.ok) << "step " << s.name << " failed: " << s.error;
    EXPECT_FALSE(res.report_path.empty());
}

// --- Gap 9: a failing upstream step must propagate ---------------
// A zero-size geometry yields a degenerate bbox -> geo build
// fails -> the whole run must report ok == false and every
// downstream step must NOT run (upstream flag).
TEST(OrchTest, DegenerateGeoFailsPipeline) {
    auto cfg = parse_recipe(kRecipe);
    cfg.geo_w = 0.0; cfg.geo_h = 0.0; cfg.geo_d = 0.0;
    cfg.out_dir = "work_orch_fail";
    auto res = Orchestrator().run(cfg);
    EXPECT_FALSE(res.ok);
    EXPECT_FALSE(res.gate_pass);
    ASSERT_FALSE(res.steps.empty());
    EXPECT_FALSE(res.steps[0].ok);   // geo step failed
    // downstream steps never started (upstream false)
    for (size_t i = 1; i < res.steps.size(); ++i)
        EXPECT_FALSE(res.steps[i].ok);
}

// A recipe with no `verify:` block must still parse (defaults)
// and run end-to-end without throwing.
TEST(OrchTest, MissingVerifySectionUsesDefaults) {
    const char* r =
        "recipe: { name: no_verify }\n"
        "geometry: { type: box, w: 0.03, h: 0.02, d: 0.04 }\n"
        "mesh: { nx: 1, ny: 1, nz: 1 }\n"
        "solve: { n_modes: 2 }\n";
    auto cfg = parse_recipe(r);
    EXPECT_EQ(cfg.name, "no_verify");
    EXPECT_DOUBLE_EQ(cfg.bench_a, 0.0);    // default
    EXPECT_DOUBLE_EQ(cfg.tol_pct, 0.1);  // default
    cfg.out_dir = "work_orch_noverify";
    auto res = Orchestrator().run(cfg);
    ASSERT_TRUE(res.ok) << "pipeline should still run end-to-end";
    EXPECT_EQ(res.steps.size(), 7u);
}

} // namespace orch
} // namespace cavity
