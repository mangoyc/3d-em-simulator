// Production eigen solver via SLEPc (BSD) + PETSc (BSD).
// Linked ONLY when SLEPc/PETSc are found (see CMakeLists.txt); the rest
// of the codebase uses the self-contained reference solver, so core never
// depends on SLEPc to compile.
#ifdef CAVITY_SOLVE_SLEPC

#include "cavity/solve/contract.h"

#include <petsc.h>
#include <slepceps.h>   // EPS (eigenvalue problem solver) API
#include <complex>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

namespace cavity {
namespace solve {

namespace {
PetscErrorCode build_petsc(const common::CooMatrix& C, int n, Mat& M) {
    MatCreateSeqAIJ(PETSC_COMM_SELF, n, n, 9, nullptr, &M);
    for (size_t k = 0; k < C.v.size(); ++k)
        MatSetValue(M, C.i[k], C.j[k], C.v[k], ADD_VALUES);
    MatAssemblyBegin(M, MAT_FINAL_ASSEMBLY);
    MatAssemblyEnd(M, MAT_FINAL_ASSEMBLY);
    return 0;
}
} // namespace

SolveResult solve_slepc(const SolveInput& in) {
    SolveResult res;
    const int n = in.ndof;
    if (n <= 0) { res.error = "ndof <= 0"; return res; }

    Mat A, B;
    build_petsc(in.A, n, A);
    build_petsc(in.B, n, B);

    EPS eps;
    EPSCreate(PETSC_COMM_SELF, &eps);
    EPSSetOperators(eps, A, B);
    EPSSetProblemType(eps, EPS_GHEP);
    EPSSetWhichEigenpairs(eps, EPS_SMALLEST_MAGNITUDE);
    EPSSetType(eps, EPSKRYLOVSCHUR);
    EPSSetDimensions(eps, in.n_modes, PETSC_DEFAULT, PETSC_DEFAULT);
    EPSSetFromOptions(eps);
    EPSSolve(eps);

    int nconv = 0;
    EPSGetConverged(eps, &nconv);

    Vec xr;
    MatCreateVecs(A, nullptr, &xr);
    const int nm = std::min(in.n_modes, nconv < 0 ? 0 : nconv);
    for (int i = 0; i < nm; ++i) {
        PetscScalar kr, ki;
        EPSGetEigenpair(eps, i, &kr, &ki, xr, nullptr);
        const double lambda = PetscRealPart(kr);  // = omega^2
        Mode m;
        m.index = i;
        m.omega = in.c * std::sqrt(std::max(lambda, 0.0));  // true angular freq
        m.f = m.omega / (2.0 * M_PI);
        const PetscScalar* px;
        VecGetArrayRead(xr, &px);
        m.field.assign(px, px + n);
        VecRestoreArrayRead(xr, &px);
        res.modes.push_back(m);
    }
    VecDestroy(&xr);
    EPSDestroy(&eps);
    MatDestroy(&A);
    MatDestroy(&B);

    res.ok = !res.modes.empty();
    return res;
}

} // namespace solve
} // namespace cavity

#endif // CAVITY_SOLVE_SLEPC
