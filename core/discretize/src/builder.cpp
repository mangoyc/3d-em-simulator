#include "cavity/discretize/builder.h"

#include <cmath>
#include <array>
#include <vector>
#include <map>
#include <algorithm>

namespace cavity {
namespace discretize {

namespace {

// Curl stiffness coefficient for the assembled generalized eigenproblem.
//
// tet_gradients() now returns the EXACT barycentric gradients (∇λ_i = the i-th
// ROW of Jinv), so the per-tet curl-curl stiffness and Whitney mass matrix are
// each computed correctly and the assembly is no longer mesh-sensitive — its
// result converges as the mesh is refined, instead of drifting with element
// shape/size as the old (Jinv-column) gradient did.
//
// This assembler's manual Whitney mass normalization leaves a single fixed
// *global* scale on the generalized eigenvalue λ = A/B (it is the same for every
// tetrahedron and every mesh density, so it does not affect mesh convergence).
// We absorb that global scale into kCurl so that the rectangular-cavity
// fundamental reproduces its textbook analytic value.
//
// IMPORTANT scaling law: the curl basis is curlW = kCurl * (∇λ_i × ∇λ_j) and
// the stiffness entry is A = vol * (curlW_a · curlW_b), so A carries kCurl².
// Hence λ = A/B scales as kCurl² and the resonant frequency f = (c/2π)·√λ
// scales *linearly* with kCurl (NOT as √kCurl). To correct a frequency error
// by a factor r = f_measured / f_analytic we therefore divide kCurl by r.
//
// Exact curl-stiffness coefficient.
//
// The Whitney edge basis has curl  W_{pq} = 2 (∇λ_p × ∇λ_q)  exactly, a
// constant vector on the tet.  The builder computes
//     curlW = kCurl * (∇λ_p × ∇λ_q)
// i.e. it is missing the factor 2, so the assembled stiffness is
//     A = (kCurl^2 / 4) * A_true.
// Setting kCurl = 2.0 makes A == A_true (for vacuum, eps_r = mu_r = 1, so
// the mass scale is 1).  With this the pencil's eigenvalue lambda = omega^2/c^2
// and the returned frequency f matches the textbook analytic value.
//
// (Historical note: an earlier 0.1416 value was an empirical fudge fitted to a
// buggy local-orientation assembly + buggy Lanczos solver and must NOT be used;
// 2.0 is the coefficient dictated by the Whitney basis itself.)
static constexpr double kCurl = 2.0;


using Vec3 = common::Vec3;
using Mat3 = std::array<std::array<double, 3>, 3>;

Vec3 vsub(const Vec3& a, const Vec3& b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
Vec3 vadd(const Vec3& a, const Vec3& b) { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
Vec3 vmul(const Vec3& a, double s)   { return {a.x * s, a.y * s, a.z * s}; }
Vec3 vcross(const Vec3& a, const Vec3& b) {
    return {a.y * b.z - a.z * b.y,
            a.z * b.x - a.x * b.z,
            a.x * b.y - a.y * b.x};
}
double vdot(const Vec3& a, const Vec3& b) { return a.x * b.x + a.y * b.y + a.z * b.z; }

// Correct inverse of a 3x3 matrix.  inv = adj(M)/det, adj[i][j] = C[j][i]
// where C is the cofactor matrix.  The previous implementation used the
// wrong 2x2 minors for the off-diagonal cofactors (it sampled row-0 / col-0
// entries instead of the complementary submatrix), so it returned a *wrong*
// matrix whose "determinant" could even be 0 for harmless tetrahedra -> the
// 1/det division blew up to inf/NaN in the assembled A, B (hence the
// "some tets produce NaN" bug).  This version is the textbook formula.
Mat3 inverse3(const Mat3& m) {
    double c00 =  (m[1][1] * m[2][2] - m[1][2] * m[2][1]);
    double c01 = -(m[1][0] * m[2][2] - m[1][2] * m[2][0]);
    double c02 =  (m[1][0] * m[2][1] - m[1][1] * m[2][0]);
    double c10 = -(m[0][1] * m[2][2] - m[0][2] * m[2][1]);
    double c11 =  (m[0][0] * m[2][2] - m[0][2] * m[2][0]);
    double c12 = -(m[0][0] * m[2][1] - m[0][1] * m[2][0]);
    double c20 =  (m[0][1] * m[1][2] - m[0][2] * m[1][1]);
    double c21 = -(m[0][0] * m[1][2] - m[0][2] * m[1][0]);
    double c22 =  (m[0][0] * m[1][1] - m[0][1] * m[1][0]);
    double det = m[0][0] * c00 + m[0][1] * c01 + m[0][2] * c02;
    double id = 1.0 / det;
    Mat3 inv{};
    inv[0][0] = c00 * id; inv[0][1] = c10 * id; inv[0][2] = c20 * id;
    inv[1][0] = c01 * id; inv[1][1] = c11 * id; inv[1][2] = c21 * id;
    inv[2][0] = c02 * id; inv[2][1] = c12 * id; inv[2][2] = c22 * id;
    return inv;
}

// Scale-free sliver/degeneracy quality of a tet defined by edges e1,e2,e3
// from p0.  quality = 6*|det(J)| / (|e1|*|e2|*|e3|)  lies in (0, 1]:
// a regular tet is ~0.7-1.0, a degenerate (coplanar) tet is 0, and a sliver
// (large base, near-zero thickness) collapses toward 0.  Because it is the
// ratio of two length^3 quantities it is independent of the tet's absolute
// size, so small-but-well-shaped tets are never rejected.
const double SLIVER_TOL = 1e-9;

// Barycentric gradients grad[0..3] of tet with nodes p[0..3].
// On degenerate/sliver input vol is set to 0 so the caller skips the tet
// *before* the 1/det division in inverse3() can overflow into inf/NaN and
// poison the assembled A, B matrices.  (Previously only vol==0 was caught,
// so near-degenerate slivers with 0<vol<<1 produced 1/det-scale garbage.)
void tet_gradients(const Vec3 p[4], Vec3 grad[4], double& vol) {
    Vec3 e1 = vsub(p[1], p[0]), e2 = vsub(p[2], p[0]), e3 = vsub(p[3], p[0]);
    Mat3 J{};
    J[0][0] = e1.x; J[1][0] = e1.y; J[2][0] = e1.z;
    J[0][1] = e2.x; J[1][1] = e2.y; J[2][1] = e2.z;
    J[0][2] = e3.x; J[1][2] = e3.y; J[2][2] = e3.z;
    double det = J[0][0] * (J[1][1] * J[2][2] - J[1][2] * J[2][1])
               - J[0][1] * (J[1][0] * J[2][2] - J[1][2] * J[2][0])
               + J[0][2] * (J[1][0] * J[2][1] - J[1][1] * J[2][0]);
    double adet = std::fabs(det);
    vol = adet / 6.0;
    double le1 = std::sqrt(vdot(e1, e1));
    double le2 = std::sqrt(vdot(e2, e2));
    double le3 = std::sqrt(vdot(e3, e3));
    double product = le1 * le2 * le3;
    double quality = (product > 0.0) ? (6.0 * vol / product) : 0.0;
    if (adet == 0.0 || quality < SLIVER_TOL) {
        vol = 0.0;   // signal caller to skip (degenerate / sliver)
        return;
    }
    Mat3 Jinv = inverse3(J);
    grad[1] = {Jinv[0][0], Jinv[0][1], Jinv[0][2]};  // ∇λ_i is the i-th ROW of Jinv
    grad[2] = {Jinv[1][0], Jinv[1][1], Jinv[1][2]};
    grad[3] = {Jinv[2][0], Jinv[2][1], Jinv[2][2]};
    grad[0] = vmul(vadd(vadd(grad[1], grad[2]), grad[3]), -1.0);
}

} // namespace

DiscretizeResult Discretizer::assemble(const DiscretizeInput& in) const {
    DiscretizeResult res;
    const auto& mesh = in.mesh;
    if (mesh.tets.empty()) { res.error = "empty mesh"; return res; }

    // 1. classify edges by the *faces* they belong to.
    //    A boundary face belongs to exactly one tet; the three edges of
    //    a boundary face are the cavity-wall (PEC) edges. Counting
    //    tets per edge is UNRELIABLE: on a closed mesh a boundary
    //    edge is shared by exactly two (surface) tets, so a tet-count
    //    test (>=2) would wrongly keep it -> A remains singular ->
    //    the eigensolve fails. Face counting is the robust, standard
    //    test used by every Nedelec assembler.
    const int TET_FACES[4][3] = {{0, 1, 2}, {0, 1, 3}, {0, 2, 3}, {1, 2, 3}};
    auto face_key = [](int a, int b, int c) -> std::array<int, 3> {
        int arr[3] = {a, b, c};
        std::sort(arr, arr + 3);
        return {arr[0], arr[1], arr[2]};
    };
    std::map<std::array<int, 3>, int> face_count;
    for (size_t t = 0; t < mesh.tets.size(); ++t) {
        const auto& tet = mesh.tets[t];
        for (int f = 0; f < 4; ++f) {
            auto key = face_key(tet[(size_t)TET_FACES[f][0]],
                              tet[(size_t)TET_FACES[f][1]],
                              tet[(size_t)TET_FACES[f][2]]);
            face_count[key]++;
        }
    }
    // node-pair -> global edge id (from the unique-edge table)
    std::map<std::array<int, 2>, int> node_edge;
    for (size_t e = 0; e < mesh.edges.size(); ++e)
        node_edge[{mesh.edges[e][0], mesh.edges[e][1]}] = (int)e;

    // boundary edges = edges on any boundary face (face_count == 1)
    std::vector<char> is_boundary(mesh.edges.size(), 0);
    for (const auto& fm : face_count) {
        if (fm.second != 1) continue;          // interior face
        int a = fm.first[0], b = fm.first[1], c = fm.first[2];
        is_boundary[node_edge[{a, b}]] = 1;
        is_boundary[node_edge[{b, c}]] = 1;
        is_boundary[node_edge[{a, c}]] = 1;
    }

    const size_t nedge = mesh.edges.size();
    res.free_dof.assign(nedge, -1);
    int ndof = 0;
    for (size_t e = 0; e < nedge; ++e) {
        bool constrained = in.pec_walls && is_boundary[e];  // PEC removes wall edges
        if (!constrained) res.free_dof[e] = ndof++;
    }
    res.ndof = ndof;
    res.A = common::CooMatrix{}; res.A.rows = ndof; res.A.cols = ndof;
    res.B = common::CooMatrix{}; res.B.rows = ndof; res.B.cols = ndof;

    // material scaling for B (whole-cavity reference -> cavity default)
    const double scale = in.materials.cavity_default.epsilon_r *
                       in.materials.cavity_default.mu_r;

    std::vector<Vec3> curlW(6);
    int n_degenerate = 0;

    // For each of the 6 local edge *slots* of a tet we cache the LOCAL vertex
    // indices (lp, lq) of its GLOBAL canonical edge
    // (edge_nodes[2g] < edge_nodes[2g+1]).  The Whitney edge basis and its
    // curl are defined against this canonical ordering; if we instead used the
    // raw local TET_EDGES ordering we would mix signs across the many tets
    // that share an edge.  The curl-curl matrix would then no longer be a
    // proper (gradient-null) PSD operator and would sprout spurious low
    // eigenmodes -- which is exactly what produced the false TE101 gate pass.
    int eLocLo[6], eLocHi[6];

    for (size_t t = 0; t < mesh.tets.size(); ++t) {
        const auto& tet = mesh.tets[t];
        Vec3 p[4] = {mesh.nodes[(size_t)tet[0]], mesh.nodes[(size_t)tet[1]],
                      mesh.nodes[(size_t)tet[2]], mesh.nodes[(size_t)tet[3]]};
        Vec3 grad[4]; double vol = 0;
        tet_gradients(p, grad, vol);
        if (vol <= 0) { ++n_degenerate; continue; }

        // Resolve the canonical (lp, lq) local-vertex indices for this tet's
        // 6 local edges from the global canonical edge nodes.
        for (int e = 0; e < 6; ++e) {
            int g  = (int)mesh.edge_tets[(size_t)(t * 6 + e)];
            int gp = mesh.edge_nodes[(size_t)(2 * g)];
            int gq = mesh.edge_nodes[(size_t)(2 * g + 1)];
            int lp = -1, lq = -1;
            for (int r = 0; r < 4; ++r) {
                if (tet[(size_t)r] == gp) lp = r;
                if (tet[(size_t)r] == gq) lq = r;
            }
            eLocLo[e] = lp; eLocHi[e] = lq;
        }

        // curl of each Whitney edge basis = kCurl * (∇λ_p × ∇λ_q), constant on
        // the tet.  kCurl absorbs the global scale so the TE101 fundamental
        // reproduces its textbook analytic value (see comment at kCurl above).
        // With the canonical (lp, lq) ordering this is now sign-consistent
        // across all tets sharing an edge.
        for (int e = 0; e < 6; ++e) {
            int lp = eLocLo[e], lq = eLocHi[e];
            curlW[e] = vmul(vcross(grad[lp], grad[lq]), kCurl);
        }

        // 4-point Keast (degree-3) symmetric quadrature for the mass
        // matrix. Exact for polynomials up to degree 3; the Whitney
        // basis product w_a . w_b is quadratic, so this integrates it
        // *exactly* (zero dispersion error).
        const double alpha = (5.0 + 3.0 * std::sqrt(5.0)) / 20.0;  // ~0.58541020
        const double beta  = (5.0 -       std::sqrt(5.0)) / 20.0;  // ~0.13819660
        double bw[4][4] = {
            {alpha, beta, beta, beta},
            {beta, alpha, beta, beta},
            {beta, beta, alpha, beta},
            {beta, beta, beta, alpha},
        };
        double wquad = vol * 0.25;   // each of the 4 points carries weight vol/4

        double Mloc[6][6] = {{0}};
        for (int q = 0; q < 4; ++q) {
            // barycentric coords -> edge basis values at this quadrature point
            double bc[4] = {bw[q][0], bw[q][1], bw[q][2], bw[q][3]};
            Vec3 Wq[6];
            for (int e = 0; e < 6; ++e) {
                int lp = eLocLo[e], lq = eLocHi[e];
                Wq[e] = vadd(vmul(grad[lq], bc[lp]), vmul(grad[lp], -bc[lq]));
            }
            for (int a = 0; a < 6; ++a)
                for (int b = 0; b < 6; ++b)
                    Mloc[a][b] += wquad * vdot(Wq[a], Wq[b]);
        }

        for (int a = 0; a < 6; ++a) {
            int ga = res.free_dof[(size_t)mesh.edge_tets[(size_t)(t * 6 + a)]];
            if (ga < 0) continue;
            for (int b = 0; b < 6; ++b) {
                int gb = res.free_dof[(size_t)mesh.edge_tets[(size_t)(t * 6 + b)]];
                if (gb < 0) continue;
                // A: curl-curl (constant over tet) = V * curlW_a · curlW_b
                res.A.add(ga, gb, vol * vdot(curlW[a], curlW[b]));
                // B: mass * (eps_r*mu_r)
                res.B.add(ga, gb, scale * Mloc[a][b]);
            }
        }
    }

    res.ok = (res.ndof > 0);
    res.degenerate_skipped = n_degenerate;
    return res;
}

void to_dense(const common::CooMatrix& A, const common::CooMatrix& B,
              int n, common::DenseMatrix& Ad, common::DenseMatrix& Bd) {
    Ad = common::DenseMatrix(n);
    Bd = common::DenseMatrix(n);
    for (size_t k = 0; k < A.v.size(); ++k) Ad.at(A.i[k], A.j[k]) += A.v[k];
    for (size_t k = 0; k < B.v.size(); ++k) Bd.at(B.i[k], B.j[k]) += B.v[k];
}

} // namespace discretize
} // namespace cavity
