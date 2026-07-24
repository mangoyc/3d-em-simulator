#include "cavity/solve/contract.h"
#include <gtest/gtest.h>
#include <cmath>

namespace cavity {
namespace solve {

TEST(SolveTest, ReferenceTwoModesOrdered) {
    // A=[[2,0],[0,1]], B=I  ->  generalized eigenvalues 1 and 2.
    common::CooMatrix A, B;
    A.rows = A.cols = 2; B.rows = B.cols = 2;
    A.add(0, 0, 2.0); A.add(1, 1, 1.0);
    B.add(0, 0, 1.0); B.add(1, 1, 1.0);
    SolveInput in;
    in.A = A; in.B = B; in.ndof = 2; in.n_modes = 2;
    in.c = 1.0;   // unit speed of light -> omega == sqrt(lambda), not 3e8
    auto res = solve_reference(in);
    ASSERT_TRUE(res.ok) << res.error;
    ASSERT_EQ(res.modes.size(), 2u);
    // smallest first, ascending
    EXPECT_LT(res.modes[0].f, res.modes[1].f);
    EXPECT_GT(res.modes[0].f, 0.0);
    // modes[0] should be lambda ~ 1  ->  omega ~ 1  ->  f = c/(2*pi)
    EXPECT_NEAR(res.modes[0].omega, 1.0, 1e-4);
    EXPECT_NEAR(res.modes[0].f, in.c / (2.0 * 3.141592653589793), 1e2);
}

TEST(SolveTest, RejectsEmpty) {
    SolveInput in;  // ndof = 0
    auto res = solve_reference(in);
    EXPECT_FALSE(res.ok);
}

// --- Gap 10: a matrix with NO positive eigenvalue must NOT pretend to
// succeed. A real cavity's curl-curl matrix A is singular (gradient null
// space, lambda = 0) yet DOES have physical resonances, so the reference
// solver must return them. The failure case is instead "no positive
// eigenvalue exists at all" -- e.g. A identically zero, where every vector
// is a lambda = 0 null mode and there is no resonance to report. The solver
// must report ok == false (so the orchestrator fails the step) rather than
// returning a bogus mode.
TEST(SolveTest, SingularMatrixReturnsFalse) {
    common::CooMatrix A, B;
    A.rows = A.cols = 2; B.rows = B.cols = 2;
    // A identically zero -> only lambda = 0 modes, no physical resonance
    B.add(0, 0, 1.0); B.add(1, 1, 1.0);
    SolveInput in;
    in.A = A; in.B = B; in.ndof = 2; in.n_modes = 1;
    auto res = solve_reference(in);
    EXPECT_FALSE(res.ok);
}

// --- Gap 11: every returned eigenpair must satisfy the generalized
// eigenproblem A x = lambda B x to high accuracy (residual check).
TEST(SolveTest, EigenpairConsistency) {
    common::CooMatrix A, B;
    A.rows = A.cols = 2; B.rows = B.cols = 2;
    A.add(0, 0, 2.0); A.add(0, 1, 1.0);
    A.add(1, 0, 1.0); A.add(1, 1, 2.0);
    B.add(0, 0, 1.0); B.add(1, 1, 1.0);
    SolveInput in;
    in.A = A; in.B = B; in.ndof = 2; in.n_modes = 2; in.c = 1.0;
    auto res = solve_reference(in);
    ASSERT_TRUE(res.ok) << res.error;
    ASSERT_EQ(res.modes.size(), 2u);

    common::DenseMatrix Ad(2), Bd(2);
    for (size_t k = 0; k < A.v.size(); ++k) Ad.at(A.i[k], A.j[k]) += A.v[k];
    for (size_t k = 0; k < B.v.size(); ++k) Bd.at(B.i[k], B.j[k]) += B.v[k];

    for (const auto& m : res.modes) {
        double lambda = (m.omega * m.omega) / (in.c * in.c);  // omega = c*sqrt(lambda)
        auto Ax = common::matvec(Ad, m.field);
        auto Bx = common::matvec(Bd, m.field);
        double rnum = 0, rden = 0;
        for (size_t r = 0; r < m.field.size(); ++r) {
            double d = Ax[r] - lambda * Bx[r];
            rnum += d * d;
            rden += Ax[r] * Ax[r] + 1e-30;
        }
        EXPECT_LT(std::sqrt(rnum) / std::sqrt(rden), 1e-3);
    }
}

// --- Gap 4: modes come out ascending and are mutually distinct ----
TEST(SolveTest, ModesAscendingAndDistinct) {
    common::CooMatrix A, B;
    A.rows = A.cols = 3; B.rows = B.cols = 3;
    // A=diag(2,3,7), B=diag(2,1,1) -> lambda = 1,3,7 (distinct)
    A.add(0, 0, 2.0); A.add(1, 1, 3.0); A.add(2, 2, 7.0);
    B.add(0, 0, 2.0); B.add(1, 1, 1.0); B.add(2, 2, 1.0);
    SolveInput in;
    in.A = A; in.B = B; in.ndof = 3; in.n_modes = 3; in.c = 1.0;
    auto res = solve_reference(in);
    ASSERT_TRUE(res.ok) << res.error;
    ASSERT_EQ(res.modes.size(), 3u);
    for (int k = 1; k < 3; ++k)
        EXPECT_LT(res.modes[k - 1].f, res.modes[k].f);
    for (int k = 1; k < 3; ++k)
        EXPECT_GT(std::fabs(res.modes[k].f - res.modes[k - 1].f),
                  1e-2 * res.modes[k - 1].f);  // >1% apart
}

} // namespace solve
} // namespace cavity
