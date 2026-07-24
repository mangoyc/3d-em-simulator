#ifndef CAVITY_COMMON_MATRIX_H
#define CAVITY_COMMON_MATRIX_H

#include <vector>
#include <cstddef>
#include "cavity/common/types.h"

namespace cavity {
namespace common {

// COO sparse matrix - self-contained, no PETSc dependency.
// (FEM A, B are real symmetric; complex comes later in solve.)
struct CooMatrix {
    int rows = 0, cols = 0;
    std::vector<int> i, j;
    std::vector<double> v;
    void add(int r, int c, double val) {
        i.push_back(r); j.push_back(c); v.push_back(val);
    }
};

// Dense matrix (row-major), for small reference solves / unit tests.
struct DenseMatrix {
    int n = 0;
    std::vector<double> a;
    DenseMatrix() = default;
    explicit DenseMatrix(int n_) : n(n_), a((size_t)n_ * n_, 0.0) {}
    double& at(int r, int c) { return a[(size_t)r * n + c]; }
    double  at(int r, int c) const { return a[(size_t)r * n + c]; }
};

// y = A*x (dense)
std::vector<double> matvec(const DenseMatrix& A, const std::vector<double>& x);

// Inverse iteration: smallest-magnitude eigenpair of symmetric A.
// Reference implementation (small n only) - runs WITHOUT SLEPc, so the
// solve skill has a real, verifiable path in addition to the SLEPc stub.
bool smallest_eigen(const DenseMatrix& A, double& lambda, std::vector<double>& vec);

} // namespace common
} // namespace cavity

#endif // CAVITY_COMMON_MATRIX_H
