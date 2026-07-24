#ifndef CAVITY_DISCRETIZE_CONTRACT_H
#define CAVITY_DISCRETIZE_CONTRACT_H

#include <vector>
#include <string>
#include "cavity/common/matrix.h"
#include "cavity/mesh_parse/contract.h"
#include "cavity/material/contract.h"

namespace cavity {
namespace discretize {

// Assembles the generalized eigenproblem  A x = lambda B x  (lambda = omega^2)
// using lowest-order Nedelec (Whitney 1-form) edge elements (FR4).
//   A = curl-curl stiffness (symmetric, PSD -- singular: gradient null space
//       gives lambda = 0 spurious modes even on the free dofs)
//   B = mass * (epsilon_r * mu_r)  (symmetric, PD)
// PEC walls (closed cavity) are enforced as essential BC by removing the
// dofs living on boundary edges (edges incident to exactly one tet).
struct DiscretizeInput {
    mesh_parse::Mesh mesh;
    material::MaterialLibrary materials;
    bool pec_walls = true;          // closed cavity -> boundary edges are PEC
    int region_of_tet_default = 0;  // region id for the whole cavity (reference)
};

struct DiscretizeResult {
    bool ok = false;
    common::CooMatrix A;   // curl-curl (sparse, over free dofs)
    common::CooMatrix B;   // mass * (eps_r*mu_r) (sparse, over free dofs)
    int ndof = 0;          // number of free (interior) edge dofs
    std::vector<int> free_dof;  // global edge id -> dof index (-1 if constrained)
    std::string error;
    int degenerate_skipped = 0;  // # tets dropped as degenerate/sliver (see tet_gradients)
    bool empty() const { return !ok || ndof == 0; }
};

// Convert sparse A,B (restricted to free dofs) to dense for the reference
// inverse-iteration solver (small meshes only).
void to_dense(const common::CooMatrix& A, const common::CooMatrix& B,
              int n, common::DenseMatrix& Ad, common::DenseMatrix& Bd);

} // namespace discretize
} // namespace cavity

#endif // CAVITY_DISCRETIZE_CONTRACT_H
