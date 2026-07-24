# FEM Assembly Reference — Nedelec Edge Elements

## Overview

The discretize module implements the Finite Element Method (FEM) assembly for electromagnetic cavity eigenproblems using lowest-order Nedelec (Whitney 1-form) edge elements on tetrahedral meshes.

## Governing Equations

The electromagnetic eigenproblem for a lossless cavity is derived from Maxwell's equations:

∇ × (μ_r⁻¹ ∇ × E) = ω² ε_r E

This is discretized into the generalized matrix eigenproblem:

**A x = λ B x** where λ = ω²

## Matrix Definitions

### Curl-Curl Stiffness Matrix A

A_ij = ∫_Ω (∇ × N_i) · (μ_r⁻¹ ∇ × N_j) dΩ

Where N_i, N_j are Nedelec edge basis functions. For lowest-order elements on tetrahedra, the curl of a Nedelec basis function is constant within each element.

### Mass Matrix B

B_ij = ∫_Ω (ε_r · μ_r) N_i · N_j dΩ

The mass matrix is weighted by the product of relative permittivity and permeability for each element's material region.

## Nedelec Edge Elements (Whitney 1-forms)

For a tetrahedron with vertices (v₀, v₁, v₂, v₃), the lowest-order Nedelec basis function associated with edge (vₐ, vᵦ) is:

N_e = λₐ ∇λᵦ − λᵦ ∇λₐ

Where λₐ, λᵦ are the barycentric coordinates of vertices a and b.

### Properties

- Tangential continuity across element faces (conforming in H(curl))
- 6 DOFs per tetrahedron (one per edge)
- Constant curl within each element
- Correctly models the null space of the curl operator

## DOF Mapping

- Each edge in the mesh corresponds to one degree of freedom
- Global edge numbering provides the DOF index
- Boundary edges (incident to exactly one tetrahedron) are PEC-constrained

## PEC Boundary Conditions

For a closed cavity with Perfect Electric Conductor walls:
- Boundary edges are identified (edges on mesh boundary faces)
- DOFs on boundary edges are eliminated (essential boundary condition)
- The `free_dof` array maps global edge indices to interior DOF indices (-1 for constrained)
- Matrices A, B are assembled only over free (interior) DOFs

## Assembly Algorithm

1. Build global edge table from tetrahedral connectivity
2. Identify boundary edges (PEC DOFs to constrain)
3. Create free DOF mapping (interior edges → sequential indices)
4. For each tetrahedron:
   a. Compute element geometry (Jacobian, volume)
   b. Compute local stiffness and mass matrices (6×6 per tet)
   c. Look up material properties (ε_r, μ_r) for the element's region
   d. Scatter local contributions to global sparse A and B matrices
5. Return COO sparse matrices restricted to free DOFs

## Sparse Matrix Storage (COO Format)

Output matrices use coordinate (COO) format:
- `i[]`: row indices (0-based)
- `j[]`: column indices (0-based)
- `v[]`: non-zero values

This format allows direct construction during assembly and easy conversion to CSR/CSC for solvers.

## References

- Nedelec, J.C. "Mixed finite elements in R³" (1980)
- Whitney, H. "Geometric Integration Theory" (1957)
- Monk, P. "Finite Element Methods for Maxwell's Equations" (2003)
- Jin, J.M. "The Finite Element Method in Electromagnetics" (2014)
