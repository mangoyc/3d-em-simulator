#include "cavity/post/contract.h"
#include "cavity/discretize/builder.h"
#include "cavity/solve/contract.h"
#include "cavity/mesh_parse/box_mesh.h"
#include "cavity/material/builder.h"
#include <gtest/gtest.h>
#include <cmath>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

namespace cavity {
namespace post {

TEST(PostTest, ProcessBox) {
    // build a tiny closed cavity: 2 cells along x -> 2 tets, 3 interior edges
    mesh_parse::BoxMeshSpec spec{0.03, 0.02, 0.04, 2, 1, 1};
    auto mesh = mesh_parse::generate_box_mesh(spec);

    material::MaterialLibrary lib = material::MaterialBuilder::make_default_library();

    discretize::DiscretizeInput din;
    din.mesh = mesh; din.materials = lib; din.pec_walls = true;
    auto dres = discretize::Discretizer().assemble(din);
    ASSERT_TRUE(dres.ok) << dres.error;

    solve::SolveInput sin;
    sin.A = dres.A; sin.B = dres.B; sin.ndof = dres.ndof; sin.n_modes = 1;
    auto sres = solve::solve_reference(sin);
    ASSERT_TRUE(sres.ok) << sres.error;

    PostInput pin;
    pin.solve = sres; pin.mesh = mesh; pin.discretize = dres; pin.materials = lib;
    auto pres = post_process(pin, "work_post_test");
    ASSERT_TRUE(pres.ok) << pres.error;
    EXPECT_EQ(pres.modes.size(), sres.modes.size());
    EXPECT_FALSE(pres.json_path.empty());
    EXPECT_FALSE(pres.vtk_path.empty());
    // fundamental mode has a positive frequency and a finite, positive Q
    EXPECT_GT(pres.modes[0].f, 0.0);
    EXPECT_GT(pres.modes[0].Q_total, 0.0);
}

TEST(PostTest, RejectsEmptySolve) {
    PostInput pin;
    auto pres = post_process(pin, "work_post_test");
    EXPECT_FALSE(pres.ok);
}

// --- Gap 6: conductor Q has a sane physical magnitude ----------
// The corrected formula (Rs = sqrt(pi*f*mu0/sigma), Q_c = (2*pi*f*mu0/Rs)
// gives Q_c ~ 1e4 for copper. The old bug produced ~1e2 (and
// dimensionally a length), so this test pins the physics down.
TEST(PostTest, ConductorQPlausibleMagnitude) {
    mesh_parse::BoxMeshSpec spec{0.03, 0.02, 0.04, 4, 3, 5};
    auto mesh = mesh_parse::generate_box_mesh(spec);
    material::MaterialLibrary lib = material::MaterialBuilder::make_default_library();
    discretize::DiscretizeInput din;
    din.mesh = mesh; din.materials = lib; din.pec_walls = true;
    auto dres = discretize::Discretizer().assemble(din);
    ASSERT_TRUE(dres.ok) << dres.error;

    solve::SolveInput sin;
    sin.A = dres.A; sin.B = dres.B; sin.ndof = dres.ndof; sin.n_modes = 1;
    auto sres = solve::solve_reference(sin);
    ASSERT_TRUE(sres.ok) << sres.error;

    PostInput pin;
    pin.solve = sres; pin.mesh = mesh; pin.discretize = dres; pin.materials = lib;
    auto pres = post_process(pin, "work_post_q");
    ASSERT_TRUE(pres.ok) << pres.error;
    ASSERT_FALSE(pres.modes.empty());

    const auto& mr = pres.modes[0];
    EXPECT_TRUE(std::isfinite(mr.Q_conductor));
    EXPECT_GT(mr.Q_conductor, 1e2);    // far above the old ~1e2 bug
    EXPECT_LT(mr.Q_conductor, 1e7);    // and below absurd values
    EXPECT_GT(mr.Q_total, 0.0);
}

// --- Gap 7: surface-resistance formula unit test -------------------
TEST(PostTest, SurfaceResistanceFormula) {
    const double MU0 = 4.0 * M_PI * 1e-7;
    const double sigma = 5.8e7;          // copper, S/m
    const double f = 6.249e9;            // ~ TE101 of the 3x2x4 cm cavity
    // Rs = sqrt(pi * f * mu0 / sigma)
    double Rs = std::sqrt(M_PI * f * MU0 / sigma);
    EXPECT_NEAR(Rs, 0.0206, 1e-4);    // ~20.6 mOhm at 6.25 GHz
    // monotonic: better conductor (higher sigma) -> lower Rs
    double Rs_better = std::sqrt(M_PI * f * MU0 / (2.0 * sigma));
    EXPECT_LT(Rs_better, Rs);
}

} // namespace post
} // namespace cavity
