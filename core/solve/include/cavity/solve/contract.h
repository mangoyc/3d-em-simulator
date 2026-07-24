#ifndef CAVITY_SOLVE_CONTRACT_H
#define CAVITY_SOLVE_CONTRACT_H

#include <vector>
#include <string>
#include "cavity/common/matrix.h"

namespace cavity {
namespace solve {

struct SolveInput {
    common::CooMatrix A, B;  // curl-curl and (eps_r*mu_r)*mass
    int ndof = 0;
    int n_modes = 6;
    double c = 299792458.0;    // speed of light (reference f computation)
};

struct Mode {
    int index = 0;
    double omega = 0;              // rad/s
    double f = 0;                 // Hz, f = c*omega/(2*pi)
    std::vector<double> field;     // eigenfield on free dofs
};

struct SolveResult {
    bool ok = false;
    std::vector<Mode> modes;
    std::string error;
};

// Reference solver (no SLEPc): dense generalized inverse iteration with
// B-orthogonal deflation (project each iterate into the complement of the
// already-found eigenpairs). Self-contained; good for small reference
// meshes. The SLEPc production path is solve_slepc() (cavity_solve_slepc).
SolveResult solve_reference(const SolveInput& in);

// Unified entry point. Uses the SLEPc production solver when it was
// compiled in (CAVITY_SOLVE_SLEPC), otherwise the self-contained
// reference inverse-iteration solver. Both honour the same SolveInput /
// SolveResult contract, so callers (orch) never branch on dependencies.
SolveResult solve(const SolveInput& in);

#ifdef CAVITY_SOLVE_SLEPC
// Production eigen solver (SLEPc + PETSc). Defined only when the
// SLEPc backend is compiled in (see solver_slepc.cpp).
SolveResult solve_slepc(const SolveInput& in);
#endif

} // namespace solve
} // namespace cavity

#endif // CAVITY_SOLVE_CONTRACT_H
