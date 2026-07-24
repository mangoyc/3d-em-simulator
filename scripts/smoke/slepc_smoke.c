#include <math.h>
#include <stdio.h>

#include <slepceps.h>

int main(int argc, char **argv) {
    PetscErrorCode ierr;
    Mat a;
    EPS eps;
    PetscInt converged = 0;
    PetscScalar eigenvalue = 0.0;
    PetscReal error = 0.0;

    ierr = SlepcInitialize(&argc, &argv, NULL, NULL);
    if (ierr) return (int)ierr;

    ierr = MatCreateSeqAIJ(PETSC_COMM_SELF, 2, 2, 1, NULL, &a);
    if (ierr) goto cleanup_runtime;

    ierr = MatSetValue(a, 0, 0, 2.0, INSERT_VALUES);
    if (ierr) goto cleanup_matrix;
    ierr = MatSetValue(a, 1, 1, 3.0, INSERT_VALUES);
    if (ierr) goto cleanup_matrix;
    ierr = MatAssemblyBegin(a, MAT_FINAL_ASSEMBLY);
    if (ierr) goto cleanup_matrix;
    ierr = MatAssemblyEnd(a, MAT_FINAL_ASSEMBLY);
    if (ierr) goto cleanup_matrix;

    ierr = EPSCreate(PETSC_COMM_SELF, &eps);
    if (ierr) goto cleanup_matrix;
    ierr = EPSSetOperators(eps, a, NULL);
    if (ierr) goto cleanup_eps;
    ierr = EPSSetProblemType(eps, EPS_HEP);
    if (ierr) goto cleanup_eps;
    ierr = EPSSetWhichEigenpairs(eps, EPS_SMALLEST_REAL);
    if (ierr) goto cleanup_eps;
    ierr = EPSSetDimensions(eps, 1, PETSC_DEFAULT, PETSC_DEFAULT);
    if (ierr) goto cleanup_eps;
    ierr = EPSSetTolerances(eps, 1e-10, 100);
    if (ierr) goto cleanup_eps;
    ierr = EPSSolve(eps);
    if (ierr) goto cleanup_eps;
    ierr = EPSGetConverged(eps, &converged);
    if (ierr) goto cleanup_eps;
    if (converged < 1) {
        fprintf(stderr, "SLEPc smoke test failed: no converged eigenpair\n");
        ierr = PETSC_ERR_NOT_CONVERGED;
        goto cleanup_eps;
    }

    ierr = EPSGetEigenvalue(eps, 0, &eigenvalue, NULL);
    if (ierr) goto cleanup_eps;
    ierr = EPSComputeError(eps, 0, EPS_ERROR_RELATIVE, &error);
    if (ierr) goto cleanup_eps;

    printf("SLEPc smoke: lambda=%.12g relative_error=%.3e\n",
           (double)PetscRealPart(eigenvalue), (double)error);
    if (fabs((double)PetscRealPart(eigenvalue) - 2.0) > 1e-8 || error > 1e-8) {
        fprintf(stderr, "SLEPc smoke test failed: unexpected eigenpair\n");
        ierr = PETSC_ERR_PLIB;
    }

cleanup_eps:
    EPSDestroy(&eps);
cleanup_matrix:
    MatDestroy(&a);
cleanup_runtime:
    SlepcFinalize();
    return (int)ierr;
}
