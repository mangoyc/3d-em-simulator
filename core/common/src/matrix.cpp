#include "cavity/common/matrix.h"

#include <cmath>
#include <utility>
#include <algorithm>

namespace cavity {
namespace common {

std::vector<double> matvec(const DenseMatrix& A, const std::vector<double>& x) {
    std::vector<double> y((size_t)A.n, 0.0);
    for (int r = 0; r < A.n; ++r)
        for (int c = 0; c < A.n; ++c)
            y[(size_t)r] += A.at(r, c) * x[(size_t)c];
    return y;
}

// Solve A*x = b via dense Gaussian elimination (reference).
static bool solve_linear(const DenseMatrix& A, const std::vector<double>& b,
                         std::vector<double>& x) {
    const int n = A.n;
    if (n == 0) return false;
    DenseMatrix M(n);
    std::vector<double> rhs = b;
    for (int r = 0; r < n; ++r)
        for (int c = 0; c < n; ++c) M.at(r, c) = A.at(r, c);
    for (int p = 0; p < n; ++p) {
        int piv = p;
        double best = std::fabs(M.at(p, p));
        for (int r = p + 1; r < n; ++r) {
            double v = std::fabs(M.at(r, p));
            if (v > best) { best = v; piv = r; }
        }
        if (best < 1e-14) return false;
        if (piv != p) {
            for (int c = 0; c < n; ++c) std::swap(M.at(p, c), M.at(piv, c));
            std::swap(rhs[(size_t)p], rhs[(size_t)piv]);
        }
        double d = M.at(p, p);
        for (int c = p; c < n; ++c) M.at(p, c) /= d;
        rhs[(size_t)p] /= d;
        for (int r = 0; r < n; ++r) {
            if (r == p) continue;
            double f = M.at(r, p);
            if (f == 0.0) continue;
            for (int c = p; c < n; ++c) M.at(r, c) -= f * M.at(p, c);
            rhs[(size_t)r] -= f * rhs[(size_t)p];
        }
    }
    x = std::move(rhs);
    return true;
}

bool smallest_eigen(const DenseMatrix& A, double& lambda, std::vector<double>& vec) {
    const int n = A.n;
    if (n == 0) return false;
    // shift well below the smallest eigenvalue so (A - sigma*I) is invertible
    double shift = 0.0;
    for (int r = 0; r < n; ++r) shift = std::min(shift, A.at(r, r));
    shift -= 1.0;
    DenseMatrix T(n);
    for (int r = 0; r < n; ++r)
        for (int c = 0; c < n; ++c)
            T.at(r, c) = A.at(r, c) - (r == c ? shift : 0.0);

    std::vector<double> x((size_t)n, 1.0 / std::sqrt((double)n));
    std::vector<double> y((size_t)n);
    const int iters = 300;
    for (int k = 0; k < iters; ++k) {
        if (!solve_linear(T, x, y)) return false;
        double norm = 0.0;
        for (double v : y) norm += v * v;
        norm = std::sqrt(norm);
        if (norm < 1e-14) return false;
        for (int r = 0; r < n; ++r) x[(size_t)r] = y[(size_t)r] / norm;
    }
    std::vector<double> Ax = matvec(A, x);
    double num = 0.0, den = 0.0;
    for (int r = 0; r < n; ++r) {
        num += x[(size_t)r] * Ax[(size_t)r];
        den += x[(size_t)r] * x[(size_t)r];
    }
    lambda = num / den;
    vec = x;
    return true;
}

} // namespace common
} // namespace cavity
