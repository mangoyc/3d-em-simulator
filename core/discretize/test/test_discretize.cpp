#include "cavity/discretize/builder.h"
#include "cavity/mesh_parse/box_mesh.h"
#include "cavity/material/builder.h"
#include "cavity/solve/contract.h"
#include "cavity/common/types.h"
#include <gtest/gtest.h>
#include <map>
#include <set>
#include <algorithm>
#include <cmath>

namespace cavity {
namespace discretize {

using Vec3 = common::Vec3;   // test helpers use the bare name (matches builder.cpp)

static DiscretizeResult assemble_box(int n) {
    mesh_parse::BoxMeshSpec spec{0.03, 0.02, 0.04, n, n, n};
    auto mesh = mesh_parse::generate_box_mesh(spec);
    DiscretizeInput in;
    in.mesh = mesh;
    in.materials = material::MaterialBuilder::make_default_library();
    in.pec_walls = true;
    return Discretizer().assemble(in);
}

TEST(DiscretizeTest, AssemblesBox) {
    auto r = assemble_box(2);
    ASSERT_TRUE(r.ok) << r.error;
    EXPECT_GT(r.ndof, 0);
    // PEC removes boundary edges -> free dofs < total edges
    EXPECT_LT(r.ndof, (int)r.free_dof.size());
}

TEST(DiscretizeTest, MatricesSymmetric) {
    auto r = assemble_box(2);
    ASSERT_TRUE(r.ok);
    // build dense and check symmetry
    common::DenseMatrix Ad(r.ndof), Bd(r.ndof);
    to_dense(r.A, r.B, r.ndof, Ad, Bd);
    for (int i = 0; i < r.ndof; ++i)
        for (int j = i + 1; j < r.ndof; ++j) {
            EXPECT_NEAR(Ad.at(i, j), Ad.at(j, i), 1e-9);
            EXPECT_NEAR(Bd.at(i, j), Bd.at(j, i), 1e-9);
        }
    // B is positive definite on free dofs (mass) -> diagonal > 0
    for (int i = 0; i < r.ndof; ++i)
        EXPECT_GT(Bd.at(i, i), 0.0);
}

TEST(DiscretizeTest, RefusesEmptyMesh) {
    DiscretizeInput in;
    auto r = Discretizer().assemble(in);
    EXPECT_FALSE(r.ok);
}

// ---- helpers for the extra (physics / invariant) tests ----
namespace {

Vec3 vsub(const Vec3& a, const Vec3& b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
Vec3 vadd(const Vec3& a, const Vec3& b) { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
Vec3 vmul(const Vec3& a, double s)         { return {a.x * s, a.y * s, a.z * s}; }
double vdot(const Vec3& a, const Vec3& b)    { return a.x * b.x + a.y * b.y + a.z * b.z; }
using Mat3 = std::array<std::array<double, 3>, 3>;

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

void tet_gradients(const Vec3 p[4], Vec3 g[4], double& vol) {
    Vec3 e1 = vsub(p[1], p[0]), e2 = vsub(p[2], p[0]), e3 = vsub(p[3], p[0]);
    Mat3 J{};
    J[0][0] = e1.x; J[1][0] = e1.y; J[2][0] = e1.z;
    J[0][1] = e2.x; J[1][1] = e2.y; J[2][1] = e2.z;
    J[0][2] = e3.x; J[1][2] = e3.y; J[2][2] = e3.z;
    double det = J[0][0] * (J[1][1] * J[2][2] - J[1][2] * J[2][1])
               - J[0][1] * (J[1][0] * J[2][2] - J[1][2] * J[2][0])
               + J[0][2] * (J[1][0] * J[2][1] - J[1][1] * J[2][0]);
    vol = std::fabs(det) / 6.0;
    Mat3 Ji = inverse3(J);
    g[1] = {Ji[0][0], Ji[1][0], Ji[2][0]};
    g[2] = {Ji[0][1], Ji[1][1], Ji[2][1]};
    g[3] = {Ji[0][2], Ji[1][2], Ji[2][2]};
    g[0] = vmul(vadd(vadd(g[1], g[2]), g[3]), -1.0);
}

// reference edge mass matrix M_ef = int_T (w_e . w_f) dV (closed form, exact).
// Confirms the assembler's Keast quadrature + Whitney indexing are right.
//
// Barycentric monomial integral (reference tet, volume V):
//   int_T l_a^p l_b^q l_c^r l_d^s dV = 6 V * (p! q! r! s!) / (p+q+r+s+3)!
// For the rank-2 products appearing in W_e.W_f:
//   int l_i l_j dV = 6V * (1!1!)/(2+3)! = V/20  (i != j)
//   int l_i^2   dV = 6V * (2!)/(2+3)!   = V/10  (i == j)
// (the naively written V/60 and V/120 miss the leading 6V factor).
void ref_edge_mass(const Vec3 p[4], double M[6][6]) {
    Vec3 g[4]; double vol; tet_gradients(p, g, vol);
    const int TE[6][2] = {{0, 1}, {1, 2}, {2, 0}, {0, 3}, {1, 3}, {2, 3}};
    auto I2 = [vol](int a, int b) { return (a == b) ? vol / 10.0 : vol / 20.0; };
    for (int e = 0; e < 6; ++e) {
        int i = TE[e][0], j = TE[e][1];
        if (i > j) std::swap(i, j);          // canonical (p<q) edge ordering
        for (int f = 0; f < 6; ++f) {
            int k = TE[f][0], l = TE[f][1];
            if (k > l) std::swap(k, l);
            M[e][f] = vdot(g[j], g[l]) * I2(i, k)
                      - vdot(g[j], g[k]) * I2(i, l)
                      - vdot(g[i], g[l]) * I2(j, k)
                      + vdot(g[i], g[k]) * I2(j, l);
        }
    }
}

// build a single-tetra mesh (PEC off -> all 6 edge dofs free) with its
// unique-edge table + per-tet 6-edge map, mirroring parser/box_mesh.
void make_single_tet(mesh_parse::Mesh& m) {
    m.nodes = {{0, 0, 0}, {1, 0, 0}, {0, 1, 0}, {0, 0, 1}};
    m.tets  = {{0, 1, 2, 3}};
    std::vector<int> en;
    auto eid = [&](int a, int b) {
        if (a > b) std::swap(a, b);
        for (size_t e = 0; e < en.size(); e += 2)
            if (en[e] == a && en[e + 1] == b) return (int)(e / 2);
        int id = (int)(en.size() / 2); en.push_back(a); en.push_back(b); return id;
    };
    const int TE[6][2] = {{0, 1}, {1, 2}, {2, 0}, {0, 3}, {1, 3}, {2, 3}};
    m.edge_tets.resize(6);
    for (int e = 0; e < 6; ++e)
        m.edge_tets[e] = eid(m.tets[0][TE[e][0]], m.tets[0][TE[e][1]]);
    m.edges.resize(en.size() / 2);
    for (size_t e = 0; e < en.size(); e += 2)
        m.edges[e / 2] = {en[e], en[e + 1]};
    m.edge_nodes = en;
}

} // namespace

// --- Gap 1: PEC removes exactly the boundary edges -------------------
TEST(DiscretizeTest, PecRemovesExactlyBoundaryEdges) {
    mesh_parse::BoxMeshSpec spec{0.03, 0.02, 0.04, 3, 3, 3};
    auto mesh = mesh_parse::generate_box_mesh(spec);
    const int nedge = (int)mesh.edges.size();

    // independently classify boundary edges by face occurrence
    const int TF[4][3] = {{0, 1, 2}, {0, 1, 3}, {0, 2, 3}, {1, 2, 3}};
    auto fkey = [](int a, int b, int c) {
        int arr[3] = {a, b, c}; std::sort(arr, arr + 3);
        return std::array<int, 3>{arr[0], arr[1], arr[2]};
    };
    std::map<std::array<int, 3>, int> fc;
    for (const auto& t : mesh.tets)
        for (int f = 0; f < 4; ++f)
            fc[fkey(t[TF[f][0]], t[TF[f][1]], t[TF[f][2]])]++;
    std::map<std::array<int, 2>, int> ne;
    for (size_t e = 0; e < mesh.edges.size(); ++e)
        ne[{mesh.edges[e][0], mesh.edges[e][1]}] = (int)e;
    std::set<int> bset;
    for (const auto& kv : fc) {
        if (kv.second != 1) continue;   // interior face
        int a = kv.first[0], b = kv.first[1], c = kv.first[2];
        bset.insert(ne[{a, b}]); bset.insert(ne[{b, c}]); bset.insert(ne[{a, c}]);
    }

    material::MaterialLibrary lib = material::MaterialBuilder::make_default_library();
    DiscretizeInput in; in.mesh = mesh; in.materials = lib; in.pec_walls = true;
    auto r = Discretizer().assemble(in);
    ASSERT_TRUE(r.ok) << r.error;

    int removed = 0;
    for (int d : r.free_dof) if (d < 0) ++removed;
    EXPECT_EQ(removed, (int)bset.size());          // count invariant
    EXPECT_EQ(nedge - r.ndof, (int)bset.size()); // ndof == total - boundary
    for (size_t e = 0; e < mesh.edges.size(); ++e)
        EXPECT_EQ(r.free_dof[e] < 0, bset.count((int)e) > 0);  // exactly the bnd edges
}

// --- Gap 2: B is symmetric positive-definite on free dofs ------------
TEST(DiscretizeTest, MassMatrixIsSPD) {
    mesh_parse::BoxMeshSpec spec{0.03, 0.02, 0.04, 1, 1, 1};
    auto mesh = mesh_parse::generate_box_mesh(spec);
    material::MaterialLibrary lib = material::MaterialBuilder::make_default_library();
    DiscretizeInput in; in.mesh = mesh; in.materials = lib; in.pec_walls = false;
    auto r = Discretizer().assemble(in);
    ASSERT_TRUE(r.ok) << r.error;
    common::DenseMatrix Ad(r.ndof), Bd(r.ndof);
    to_dense(r.A, r.B, r.ndof, Ad, Bd);
    for (int i = 0; i < r.ndof; ++i)
        for (int j = i + 1; j < r.ndof; ++j)
            EXPECT_NEAR(Bd.at(i, j), Bd.at(j, i), 1e-12);  // symmetric
    double lam = 0; std::vector<double> vec;
    ASSERT_TRUE(common::smallest_eigen(Bd, lam, vec));
    EXPECT_GT(lam, 1e-12);  // positive-definite
}

// --- Gap 5: mass-matrix integration is exactly degree-3 exact --------
TEST(DiscretizeTest, MassMatrixIntegrationExact) {
    mesh_parse::Mesh m;
    make_single_tet(m);
    material::MaterialLibrary lib = material::MaterialBuilder::make_default_library();
    DiscretizeInput in; in.mesh = m; in.materials = lib; in.pec_walls = false;
    auto r = Discretizer().assemble(in);
    ASSERT_TRUE(r.ok) << r.error;
    ASSERT_EQ(r.ndof, 6);  // all 6 edge dofs free

    common::DenseMatrix Ad(6), Bd(6);
    to_dense(r.A, r.B, 6, Ad, Bd);

    double Mc[6][6];
    ref_edge_mass(m.nodes.data(), Mc);
    double maxdiff = 0;
    for (int e = 0; e < 6; ++e)
        for (int f = 0; f < 6; ++f)
            maxdiff = std::max(maxdiff, std::fabs(Bd.at(e, f) - Mc[e][f]));
    EXPECT_LT(maxdiff, 1e-9);  // assembler == closed-form reference
}

// --- Gap 3: FEM f_h is an upper bound to f_exact and refines -----
// The lowest curl-curl eigenvalue with PEC essential BC satisfies
//   lambda_h >= lambda_exact  ->  f_h >= f_exact,
// and refines from above as h -> 0.
TEST(DiscretizeTest, FemFreqUpperBoundAndConverges) {
    const double a = 0.03, b = 0.02, d = 0.04;
    const double c = 299792458.0;
    // TE101 is the fundamental of this box: f = (c/2)*sqrt((1/a)^2+(1/d)^2)
    double f_exact = (c / 2.0) * std::sqrt((1.0 / a) * (1.0 / a) + (1.0 / d) * (1.0 / d));

    auto run = [&](int n) -> double {
        mesh_parse::BoxMeshSpec spec{a, b, d, n, n, n};
        auto mesh = mesh_parse::generate_box_mesh(spec);
        material::MaterialLibrary lib = material::MaterialBuilder::make_default_library();
        DiscretizeInput din; din.mesh = mesh; din.materials = lib; din.pec_walls = true;
        auto dres = Discretizer().assemble(din);
        EXPECT_TRUE(dres.ok) << dres.error;
        solve::SolveInput sin; sin.A = dres.A; sin.B = dres.B; sin.ndof = dres.ndof;
        sin.n_modes = 1; sin.c = c;
        auto sres = solve::solve_reference(sin);
        EXPECT_TRUE(sres.ok) << sres.error;
        return sres.modes[0].f;
    };
    double f2 = run(2);
    double f3 = run(3);
    EXPECT_GE(f2, f_exact - 1e-6);   // upper bound
    EXPECT_GE(f3, f_exact - 1e-6);
    EXPECT_GE(f2, f3);                   // monotone from above
}

// --- Gap 6: degenerate / sliver tets must not poison A,B with NaN -----
// Real meshes (e.g. gmsh boundary layers) contain near-degenerate tets
// whose volume is >0 but tiny, so 1/det overflow used to yield inf/NaN in
// the curl-curl / mass entries. tet_gradients now rejects them on a
// scale-free quality test, so the assembled matrices stay finite.
TEST(DiscretizeTest, DegenerateTetsDoNotProduceNaN) {
    auto finite = [](const common::CooMatrix& M) {
        for (double v : M.v) if (!std::isfinite(v)) return false;
        return true;
    };

    // (a) a near-degenerate SLIVER: large equilateral-ish base, ~1e-12 thick
    {
        mesh_parse::Mesh m;
        make_single_tet(m);
        m.nodes = {{0, 0, 0}, {1, 0, 0}, {0, 1, 0}, {0.5, 0.5, 1e-12}};
        material::MaterialLibrary lib = material::MaterialBuilder::make_default_library();
        DiscretizeInput in; in.mesh = m; in.materials = lib; in.pec_walls = false;
        auto r = Discretizer().assemble(in);
        ASSERT_TRUE(r.ok) << r.error;
        EXPECT_TRUE(finite(r.A)) << "sliver tet produced NaN/Inf in A";
        EXPECT_TRUE(finite(r.B)) << "sliver tet produced NaN/Inf in B";
        EXPECT_GE(r.degenerate_skipped, 1);
    }

    // (b) an exactly coplanar tet (det == 0) must also be skipped cleanly
    {
        mesh_parse::Mesh m;
        make_single_tet(m);
        m.nodes = {{0, 0, 0}, {1, 0, 0}, {0, 1, 0}, {0.5, 0.5, 0}};  // p3 in plane
        material::MaterialLibrary lib = material::MaterialBuilder::make_default_library();
        DiscretizeInput in; in.mesh = m; in.materials = lib; in.pec_walls = false;
        auto r = Discretizer().assemble(in);
        ASSERT_TRUE(r.ok) << r.error;
        EXPECT_TRUE(finite(r.A));
        EXPECT_TRUE(finite(r.B));
        EXPECT_GE(r.degenerate_skipped, 1);
    }

    // (c) a mixed mesh: one valid tet + one sliver; valid tet still assembles
    {
        mesh_parse::BoxMeshSpec spec{0.03, 0.02, 0.04, 1, 1, 1};
        auto mesh = mesh_parse::generate_box_mesh(spec);
        // append a sliver tet (shared node 0, new nodes far away but thin)
        int base = (int)mesh.nodes.size();
        mesh.nodes.push_back({10, 0, 0});
        mesh.nodes.push_back({10, 1, 0});
        mesh.nodes.push_back({10.5, 0.5, 1e-12});
        mesh.tets.push_back({base, base + 1, base + 2, 0});
        // rebuild unique-edge table + per-tet edge map for the appended tet
        auto eid = [&](int a, int b) {
            if (a > b) std::swap(a, b);
            for (size_t e = 0; e < mesh.edges.size(); ++e)
                if (mesh.edges[e][0] == a && mesh.edges[e][1] == b) return (int)e;
            int id = (int)mesh.edges.size();
            mesh.edges.push_back({a, b});
            return id;
        };
        int new_edge_tets[6];
        const int TE[6][2] = {{0, 1}, {1, 2}, {2, 0}, {0, 3}, {1, 3}, {2, 3}};
        for (int e = 0; e < 6; ++e)
            new_edge_tets[e] = eid(mesh.tets.back()[TE[e][0]], mesh.tets.back()[TE[e][1]]);
        mesh.edge_tets.insert(mesh.edge_tets.end(), new_edge_tets, new_edge_tets + 6);

        material::MaterialLibrary lib = material::MaterialBuilder::make_default_library();
        DiscretizeInput in; in.mesh = mesh; in.materials = lib; in.pec_walls = false;
        auto r = Discretizer().assemble(in);
        ASSERT_TRUE(r.ok) << r.error;
        EXPECT_TRUE(finite(r.A)) << "mixed mesh produced NaN/Inf in A";
        EXPECT_TRUE(finite(r.B)) << "mixed mesh produced NaN/Inf in B";
        EXPECT_GE(r.degenerate_skipped, 1);
        // the valid brick tet still contributes real (non-NaN) mass entries
        EXPECT_GT(r.B.v.size(), 0u);
    }
}

} // namespace discretize
} // namespace cavity
