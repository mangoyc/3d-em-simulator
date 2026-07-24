#include "cavity/common/matrix.h"
#include <gtest/gtest.h>

namespace cavity {
namespace common {

// Symmetric matrix [[2,1],[1,2]] has eigenvalues 1 and 3.
// smallest_eigen should return lambda ~ 1 and an eigenvector ~ (1,-1)/sqrt(2).
TEST(CommonMatrixTest, SmallestEigen2x2) {
    DenseMatrix A(2);
    A.at(0,0) = 2.0; A.at(0,1) = 1.0;
    A.at(1,0) = 1.0; A.at(1,1) = 2.0;
    double lambda = 0;
    std::vector<double> vec;
    ASSERT_TRUE(smallest_eigen(A, lambda, vec));
    EXPECT_NEAR(lambda, 1.0, 1e-6);
    ASSERT_EQ(vec.size(), 2u);
    // eigenvector is (1,-1) up to sign
    double s = (vec[0] < 0) ? -1.0 : 1.0;
    EXPECT_NEAR(s * vec[0], 1.0 / std::sqrt(2.0), 1e-6);
    EXPECT_NEAR(s * vec[1], -1.0 / std::sqrt(2.0), 1e-6);
}

TEST(CommonMatrixTest, Matvec) {
    DenseMatrix A(2);
    A.at(0,0) = 1.0; A.at(1,1) = 2.0;
    auto y = matvec(A, {3.0, 4.0});
    ASSERT_EQ(y.size(), 2u);
    EXPECT_DOUBLE_EQ(y[0], 3.0);
    EXPECT_DOUBLE_EQ(y[1], 8.0);
}

} // namespace common
} // namespace cavity
