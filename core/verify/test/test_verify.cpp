#include "cavity/verify/contract.h"
#include <gtest/gtest.h>

namespace cavity {
namespace verify {

TEST(VerifyTest, AnalyticCubeTE101) {
    // unit cube, TE101: f = (c/2)*sqrt( (1/1)^2 + (1/1)^2 ) = (c/2)*sqrt(2)
    double f = rectangular_analytic_f("TE101", 1.0, 1.0, 1.0, 299792458.0);
    EXPECT_NEAR(f, 299792458.0 / 2.0 * std::sqrt(2.0), 1e-3);
}

TEST(VerifyTest, ExactMatchPassesGate) {
    post::PostResult pr;
    post::ModeReport m;
    m.f = rectangular_analytic_f("TE101", 0.03, 0.02, 0.04);
    pr.modes.push_back(m);

    VerifyInput in;
    in.post = pr;
    in.benchmark = BenchmarkSpec{"TE101_rectangular", "TE101", 0.03, 0.02, 0.04};
    in.tol_pct = 0.1;
    auto res = verify(in, "work_verify_test");
    ASSERT_TRUE(res.ok);
    ASSERT_FALSE(res.checks.empty());
    EXPECT_NEAR(res.checks[0].error_pct, 0.0, 1e-9);
    EXPECT_TRUE(res.gate_pass);
}

TEST(VerifyTest, LargeErrorFailsGate) {
    post::PostResult pr;
    post::ModeReport m;
    m.f = rectangular_analytic_f("TE101", 0.03, 0.02, 0.04) * 1.5; // +50%
    pr.modes.push_back(m);

    VerifyInput in;
    in.post = pr;
    in.benchmark = BenchmarkSpec{"TE101_rectangular", "TE101", 0.03, 0.02, 0.04};
    in.tol_pct = 0.1;
    auto res = verify(in, "work_verify_test");
    ASSERT_TRUE(res.ok);
    EXPECT_FALSE(res.gate_pass);
    EXPECT_GT(res.checks[0].error_pct, 0.1);
}

} // namespace verify
} // namespace cavity
