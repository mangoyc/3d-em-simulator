#include "cavity/solve/contract.h"
#include "cavity/common/matrix.h"

#include <cmath>
#include <vector>
#include <array>
#include <algorithm>
#include <cstdio>
#include <string>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

namespace cavity {
namespace solve {

namespace {

// ---- dense symmetric eigen-decomposition (cyclic Jacobi rotations) ----
// On entry A is an n x n symmetric matrix (row-major: A[i] is row i).
// On exit A is overwritten with its diagonal form, eig[k] is eigenvalue k,
// and V[:,k] (column k of V) is the corresponding unit eigenvector.
// n is small here (the reference solver is capped to modest meshes), so
// O(n^3) is perfectly adequate and unconditional stability is guaranteed.
void jacobi_eig(std::vector<std::vector<double>>& A,
                std::vector<double>& eig,
                std::vector<std::vector<double>>& V) {
    int n = (int)A.size();
    V.assign((size_t)n, std::vector<double>((size_t)n, 0.0));
    for (int i = 0; i < n; ++i) V[(size_t)i][(size_t)i] = 1.0;
    const int max_sweeps = 100;
    for (int sweep = 0; sweep < max_sweeps; ++sweep) {
        double off = 0.0;
        for (int p = 0; p < n; ++p)
            for (int q = p + 1; q < n; ++q)
                off += A[(size_t)p][(size_t)q] * A[(size_t)p][(size_t)q];
        if (off < 1e-20) break;
        for (int p = 0; p < n; ++p) {
            for (int q = p + 1; q < n; ++q) {
                if (std::fabs(A[(size_t)p][(size_t)q]) < 1e-300) continue;
                double app = A[(size_t)p][(size_t)p];
                double aqq = A[(size_t)q][(size_t)q];
                double apq = A[(size_t)p][(size_t)q];
                double phi = 0.5 * std::atan2(2.0 * apq, aqq - app);
                double c = std::cos(phi), s = std::sin(phi);
                for (int k = 0; k < n; ++k) {
                    double akp = A[(size_t)k][(size_t)p];
                    double akq = A[(size_t)k][(size_t)q];
                    A[(size_t)k][(size_t)p] = c * akp - s * akq;
                    A[(size_t)k][(size_t)q] = s * akp + c * akq;
                }
                for (int k = 0; k < n; ++k) {
                    double apk = A[(size_t)p][(size_t)k];
                    double aqk = A[(size_t)q][(size_t)k];
                    A[(size_t)p][(size_t)k] = c * apk - s * aqk;
                    A[(size_t)q][(size_t)k] = s * apk + c * aqk;
                }
                for (int k = 0; k < n; ++k) {
                    double vkp = V[(size_t)k][(size_t)p];
                    double vkq = V[(size_t)k][(size_t)q];
                    V[(size_t)k][(size_t)p] = c * vkp - s * vkq;
                    V[(size_t)k][(size_t)q] = s * vkp + c * vkq;
                }
            }
        }
    }
    eig.resize((size_t)n);
    for (int i = 0; i < n; ++i) eig[(size_t)i] = A[(size_t)i][(size_t)i];
}

} // namespace

// Reference eigensolver (no SLEPc): exact dense generalized eigendecomposition
// of the pencil (A, B) for MODEST meshes.
//
// For a cavity the curl-curl matrix A is only positive SEMI-definite: its null
// space (gradient / irrotational fields) yields lambda ~ 0 spurious "modes"
// that are NOT physical resonances.  We solve the pencil exactly via the
// standard B = L L^T Cholesky reduction:
//     A x = lambda B x   <=>   C y = lambda y,   C = L^{-1} A L^{-T},
//     x = L^{-T} y,
// so the (small, dense) symmetric eigenproblem C y = lambda y gives the exact
// eigenvalues of the pencil, and we simply DISCARD the spurious near-zero
// (gradient) eigenvalues and keep the smallest *positive* physical resonances.
//
// This is exact (to round-off) for the small verification meshes the reference
// path is meant for.  Large PEC cavities (~thousands of DOF) have an enormous
// gradient null space and are handled by SLEPc or the Python facade (scipy
// eigsh with shift-invert), which the orchestrator/gate uses in practice.
SolveResult solve_reference(const SolveInput& in) {
    SolveResult res;
    const int n = in.ndof;
    if (n <= 0) { res.error = "ndof <= 0"; return res; }

    // The dense path is O(n^3); keep it to meshes the reference solver is
    // intended for.  Larger meshes must go through SLEPc / scipy.
    const int CAP = 1500;
    if (n > CAP) {
        res.error = "reference solver supports only small meshes (ndof <= " +
                    std::to_string(CAP) +
                    "); for large PEC cavities use SLEPc or the Python facade "
                    "(scipy eigsh with shift-invert).";
        return res;
    }

    // COO -> dense (row-major) for A and B.
    std::vector<std::vector<double>> Ad((size_t)n, std::vector<double>((size_t)n, 0.0));
    std::vector<std::vector<double>> Bd((size_t)n, std::vector<double>((size_t)n, 0.0));
    for (size_t k = 0; k < in.A.v.size(); ++k)
        Ad[(size_t)in.A.i[k]][(size_t)in.A.j[k]] += in.A.v[k];
    for (size_t k = 0; k < in.B.v.size(); ++k)
        Bd[(size_t)in.B.i[k]][(size_t)in.B.j[k]] += in.B.v[k];

    // Cholesky B = L L^T  (B is SPD on the free DOFs).
    std::vector<std::vector<double>> L((size_t)n, std::vector<double>((size_t)n, 0.0));
    for (int i = 0; i < n; ++i) {
        for (int j = 0; j <= i; ++j) {
            double s = Bd[(size_t)i][(size_t)j];
            for (int k = 0; k < j; ++k)
                s -= L[(size_t)i][(size_t)k] * L[(size_t)j][(size_t)k];
            if (i == j) {
                if (s <= 0.0) { res.error = "mass matrix B is not positive definite"; return res; }
                L[(size_t)i][(size_t)j] = std::sqrt(s);
            } else {
                L[(size_t)i][(size_t)j] = s / L[(size_t)j][(size_t)j];
            }
        }
    }

    // C = L^{-1} A L^{-T}.  First Y = L^{-1} A (solve L Y = A column-wise, a
    // forward substitution).  Then C = Y L^{-T} = (L^{-1} Y^T)^T, so we form
    // M = L^{-1} Y^T by solving L M = Y^T column-wise (forward substitution)
    // and finally transpose: C = M^T.  (Right-multiplying by L^{-T} requires
    // care with the transpose -- a naive back-solve of L^T against a ROW of Y
    // computes the wrong product.)
    std::vector<std::vector<double>> Y((size_t)n, std::vector<double>((size_t)n, 0.0));
    for (int col = 0; col < n; ++col) {
        for (int i = 0; i < n; ++i) {
            double s = Ad[(size_t)i][(size_t)col];
            for (int k = 0; k < i; ++k) s -= L[(size_t)i][(size_t)k] * Y[(size_t)k][(size_t)col];
            Y[(size_t)i][(size_t)col] = s / L[(size_t)i][(size_t)i];
        }
    }
    std::vector<std::vector<double>> M((size_t)n, std::vector<double>((size_t)n, 0.0));
    for (int col = 0; col < n; ++col) {           // M = L^{-1} Y^T: column col of M
        for (int i = 0; i < n; ++i) {              // solves L u = Y^T[:,col] = Y[row col]
            double s = Y[(size_t)col][(size_t)i];  // Y's ROW col (i.e. Y^T's column col)
            for (int k = 0; k < i; ++k) s -= L[(size_t)i][(size_t)k] * M[(size_t)k][(size_t)col];
            M[(size_t)i][(size_t)col] = s / L[(size_t)i][(size_t)i];
        }
    }
    std::vector<std::vector<double>> C((size_t)n, std::vector<double>((size_t)n, 0.0));
    for (int i = 0; i < n; ++i)
        for (int j = 0; j < n; ++j) C[(size_t)i][(size_t)j] = M[(size_t)j][(size_t)i];  // C = M^T
    // Enforce symmetry (C is symmetric up to round-off).
    for (int i = 0; i < n; ++i)
        for (int j = i + 1; j < n; ++j) {
            double m = 0.5 * (C[(size_t)i][(size_t)j] + C[(size_t)j][(size_t)i]);
            C[(size_t)i][(size_t)j] = C[(size_t)j][(size_t)i] = m;
        }

    // Symmetric eigen-decomposition of C.
    std::vector<double> eig;
    std::vector<std::vector<double>> V;
    jacobi_eig(C, eig, V);

    // Ascending eigenvalue order; keep the smallest *positive* ones (skip the
    // gradient null space ~ 0).
    std::vector<int> idx((size_t)n);
    for (int i = 0; i < n; ++i) idx[(size_t)i] = i;
    std::sort(idx.begin(), idx.end(),
              [&](int a, int b) { return eig[(size_t)a] < eig[(size_t)b]; });

    for (int oi = 0; oi < n && (int)res.modes.size() < in.n_modes; ++oi) {
        int k = idx[(size_t)oi];
        double lam = eig[(size_t)k];
        if (lam <= 1e-3) continue;            // skip spurious gradient null space

        // Eigenvector of the pencil: x = L^{-T} V[:,k].
        std::vector<double> x((size_t)n, 0.0);
        for (int i = n - 1; i >= 0; --i) {
            double s = V[(size_t)i][(size_t)k];
            for (int j = i + 1; j < n; ++j) s -= L[(size_t)j][(size_t)i] * x[(size_t)j];
            x[(size_t)i] = s / L[(size_t)i][(size_t)i];
        }

        Mode mode;
        mode.index = (int)res.modes.size();
        mode.omega = in.c * std::sqrt(std::max(lam, 0.0));   // lambda = omega^2/c^2
        mode.f = mode.omega / (2.0 * M_PI);
        mode.field = x;
        res.modes.push_back(mode);
    }

    res.ok = !res.modes.empty();
    if (!res.ok) res.error = "no positive eigenvalue found (null-space only?)";
    return res;
}

SolveResult solve(const SolveInput& in) {
#ifdef CAVITY_SOLVE_SLEPC
    return solve_slepc(in);
#else
    return solve_reference(in);
#endif
}

} // namespace solve
} // namespace cavity
