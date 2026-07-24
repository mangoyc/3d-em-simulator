#include "cavity/post/contract.h"

#include <cmath>
#include <fstream>
#include <filesystem>
#include <map>
#include <array>
#include <algorithm>
#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

namespace cavity {
namespace post {

namespace {
using Vec3 = common::Vec3;
Vec3 vsub(const Vec3& a, const Vec3& b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
Vec3 vadd(const Vec3& a, const Vec3& b) { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
Vec3 vmul(const Vec3& a, double s)   { return {a.x * s, a.y * s, a.z * s}; }
Vec3 vcross(const Vec3& a, const Vec3& b) {
    return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x};
}
double vdot(const Vec3& a, const Vec3& b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
double vlen(const Vec3& a) { return std::sqrt(vdot(a, a)); }

using Mat3 = std::array<std::array<double, 3>, 3>;
// Correct inverse of a 3x3 matrix.  inv = adj(M)/det, adj[i][j] = C[j][i]
// where C is the cofactor matrix.  NOTE: the edge-basis Jacobian J is NOT
// symmetric in general, so the cofactors MUST be built from the *cross*
// minors (e.g. C[0][1] uses m[1][0], m[2][0], not m[0][1]/m[0][2]).  A
// previous buggy version re-used the row-0 entries inside the cofactors,
// which only cancelled for symmetric inputs and otherwise produced a wrong
// (near-zero) determinant -> inf/NaN gradients.  This is the textbook
// adjugate formula, identical to the one used by the discretizer.
Mat3 inverse3(const Mat3& m) {
    double c00 = (m[1][1] * m[2][2] - m[1][2] * m[2][1]);
    double c01 = -(m[1][0] * m[2][2] - m[1][2] * m[2][0]);
    double c02 = (m[1][0] * m[2][1] - m[1][1] * m[2][0]);
    double c10 = -(m[0][1] * m[2][2] - m[0][2] * m[2][1]);
    double c11 = (m[0][0] * m[2][2] - m[0][2] * m[2][0]);
    double c12 = -(m[0][0] * m[2][1] - m[0][1] * m[2][0]);
    double c20 = (m[0][1] * m[1][2] - m[0][2] * m[1][1]);
    double c21 = -(m[0][0] * m[1][2] - m[0][2] * m[1][0]);
    double c22 = (m[0][0] * m[1][1] - m[0][1] * m[1][0]);
    double det = m[0][0] * c00 + m[0][1] * c01 + m[0][2] * c02;
    double id = 1.0 / det;
    Mat3 inv{};
    inv[0][0] = c00 * id; inv[0][1] = c10 * id; inv[0][2] = c20 * id;
    inv[1][0] = c01 * id; inv[1][1] = c11 * id; inv[1][2] = c21 * id;
    inv[2][0] = c02 * id; inv[2][1] = c12 * id; inv[2][2] = c22 * id;
    return inv;
}
void tet_gradients(const Vec3 p[4], Vec3 grad[4], double& vol) {
    Vec3 e1 = vsub(p[1], p[0]), e2 = vsub(p[2], p[0]), e3 = vsub(p[3], p[0]);
    Mat3 J{};
    J[0][0] = e1.x; J[1][0] = e1.y; J[2][0] = e1.z;
    J[0][1] = e2.x; J[1][1] = e2.y; J[2][1] = e2.z;
    J[0][2] = e3.x; J[1][2] = e3.y; J[2][2] = e3.z;
    double det = J[0][0] * (J[1][1] * J[2][2] - J[1][2] * J[2][1])
               - J[0][1] * (J[1][0] * J[2][2] - J[1][2] * J[2][0])
               + J[0][2] * (J[1][0] * J[2][1] - J[1][1] * J[2][0]);
    vol = std::fabs(det) / 6.0;
    // Barycentric gradients: grad[i] = i-th ROW of J^{-1} (since
    // d(ref)/d(phys) = J^{-1} and d/dx lambda_i = J^{-1,T} d/dxi lambda_i).
    Mat3 Jinv = inverse3(J);
    grad[1] = {Jinv[0][0], Jinv[0][1], Jinv[0][2]};
    grad[2] = {Jinv[1][0], Jinv[1][1], Jinv[1][2]};
    grad[3] = {Jinv[2][0], Jinv[2][1], Jinv[2][2]};
    grad[0] = vmul(vadd(vadd(grad[1], grad[2]), grad[3]), -1.0);
}
const int TET_EDGES[6][2] = {{0,1},{1,2},{2,0},{0,3},{1,3},{2,3}};
const int TET_FACES[4][3] = {{0,1,2},{0,1,3},{0,2,3},{1,2,3}};

// curl of edge basis e (constant on tet) = 2 (grad_i x grad_j)
Vec3 edge_curl(int e, const Vec3 g[4]) {
    int i = TET_EDGES[e][0], j = TET_EDGES[e][1];
    return vmul(vcross(g[i], g[j]), 2.0);
}

} // namespace

PostResult post_process(const PostInput& in, const std::string& out_dir) {
    PostResult res;
    if (in.solve.modes.empty()) { res.error = "no modes to post-process"; return res; }
    if (in.mesh.tets.empty()) { res.error = "empty mesh"; return res; }

    const double MU0 = 4.0 * M_PI * 1e-7;
    const double sigma_w = in.materials.wall_default.sigma;   // PEC wall
    const double tandelta = in.materials.cavity_default.tandelta;

    // precompute per-tet gradients + volume + curlE for each mode
    const size_t nt = in.mesh.tets.size();
    std::vector<Vec3> grad_store(nt * 4);
    std::vector<double> vol_store(nt);
    for (size_t t = 0; t < nt; ++t) {
        const auto& tet = in.mesh.tets[t];
        Vec3 p[4] = {in.mesh.nodes[(size_t)tet[0]], in.mesh.nodes[(size_t)tet[1]],
                      in.mesh.nodes[(size_t)tet[2]], in.mesh.nodes[(size_t)tet[3]]};
        Vec3 g[4]; double vol = 0;
        tet_gradients(p, g, vol);
        for (int k = 0; k < 4; ++k) grad_store[t * 4 + k] = g[k];
        vol_store[t] = vol;
    }

    // boundary faces: face key -> (count, owning tet)
    std::map<std::array<int, 3>, std::pair<int, int>> face_map; // count, tet
    auto face_key = [](int a, int b, int c) -> std::array<int, 3> {
        int arr[3] = {a, b, c};
        std::sort(arr, arr + 3);
        return {arr[0], arr[1], arr[2]};
    };
    for (size_t t = 0; t < nt; ++t) {
        const auto& tet = in.mesh.tets[t];
        for (int f = 0; f < 4; ++f) {
            auto key = face_key(tet[(size_t)TET_FACES[f][0]],
                                tet[(size_t)TET_FACES[f][1]],
                                tet[(size_t)TET_FACES[f][2]]);
            auto it = face_map.find(key);
            if (it == face_map.end()) face_map[key] = {1, (int)t};
            else it->second.first++;
        }
    }

    for (const auto& mode : in.solve.modes) {
        ModeReport mr;
        mr.index = mode.index;
        mr.f = mode.f;

        double E_vol = 0, E_surf = 0;
        std::vector<Vec3> curlE_per_tet(nt, {0, 0, 0});
        for (size_t t = 0; t < nt; ++t) {
            Vec3 g[4] = {grad_store[t * 4 + 0], grad_store[t * 4 + 1],
                          grad_store[t * 4 + 2], grad_store[t * 4 + 3]};
            Vec3 cE{0, 0, 0};
            for (int e = 0; e < 6; ++e) {
                int gid = in.discretize.free_dof[
                    (size_t)in.mesh.edge_tets[(size_t)(t * 6 + e)]];
                if (gid < 0) continue;
                cE = vadd(cE, vmul(edge_curl(e, g), mode.field[(size_t)gid]));
            }
            curlE_per_tet[t] = cE;
            E_vol += vol_store[t] * vdot(cE, cE);
        }
        // wall loss: integrate |H_t|^2 over boundary faces (H ~ curlE up to const)
        // Surface resistance of a good conductor: Rs = sqrt(pi*f*mu0 / sigma).
        // NOTE: sigma belongs in the DENOMINATOR (the old code had it in the
        // numerator, making Rs huge and Q_c tiny ~ 1e2 -- physically wrong).
        double Rs = std::sqrt(M_PI * mr.f * MU0 / sigma_w);
        for (const auto& fm : face_map) {
            if (fm.second.first != 1) continue;   // not boundary
            int t = fm.second.second;
            const auto& tet = in.mesh.tets[t];
            // recover the 3 face nodes from the key
            int fa = fm.first[0], fb = fm.first[1], fc = fm.first[2];
            Vec3 pa = in.mesh.nodes[(size_t)fa], pb = in.mesh.nodes[(size_t)fb],
                  pc = in.mesh.nodes[(size_t)fc];
            Vec3 nrm = vcross(vsub(pb, pa), vsub(pc, pa));
            double area = 0.5 * vlen(nrm);
            if (area < 1e-18) continue;
            Vec3 nhat = vmul(nrm, 1.0 / (2.0 * area));
            Vec3 cE = curlE_per_tet[(size_t)t];
            Vec3 ct = vsub(cE, vmul(nhat, vdot(cE, nhat)));  // tangential part
            E_surf += area * vdot(ct, ct);
        }

        // conductor Q (wall loss). Derivation: stored magnetic energy
        //   W_m = (1 / (2 w^2 mu0)) * int|curl E|^2 dV = (1/(2 w^2 mu0)) E_vol
        //   dissipated power  P_c = (Rs / (2 w^2 mu0^2)) * int|(curl E)_t|^2 dS
        //                       = (Rs / (2 w^2 mu0^2)) E_surf
        //   Q_c = w * W_m / P_c   (W_m == W_e for a lossless cavity)
        //       = (2 pi f mu0 / Rs) * (E_vol / E_surf)
        // The old code used ETA0/(2 Rs) which is dimensionally [m] and
        // produced Q_c ~ 10^2 instead of the physical 10^4.
        if (E_surf > 1e-18 && Rs > 0) {
            mr.Q_conductor = (2.0 * M_PI * mr.f * MU0 / Rs) * (E_vol / E_surf);
        } else {
            mr.Q_conductor = 1e18;  // lossless wall (ideal PEC)
        }
        // dielectric Q
        if (tandelta > 0) mr.Q_dielectric = 1.0 / tandelta;
        else mr.Q_dielectric = 1e18;

        double inv = 0;
        if (mr.Q_conductor < 1e17) inv += 1.0 / mr.Q_conductor;
        if (mr.Q_dielectric < 1e17) inv += 1.0 / mr.Q_dielectric;
        mr.Q_total = (inv > 0) ? 1.0 / inv : 1e18;

        mr.label = "M" + std::to_string(mr.index);
        res.modes.push_back(mr);
    }

    res.ok = true;

    // ---- exports ----
    std::error_code ec;
    // u8path: project dir may contain non-ANSI (Chinese) chars; a narrow
    // create_directories/ofstream would fail to open the path on Windows.
    std::filesystem::create_directories(std::filesystem::u8path(out_dir), ec);

    // VTK (legacy) for the fundamental mode
    {
        std::string path = out_dir + "/fields.vtk";
        std::ofstream f(std::filesystem::u8path(path));
        if (f) {
            const auto& mode0 = in.solve.modes[0];
            std::vector<Vec3> curlE_per_tet(nt, {0, 0, 0});
            for (size_t t = 0; t < nt; ++t) {
                Vec3 g[4] = {grad_store[t * 4 + 0], grad_store[t * 4 + 1],
                              grad_store[t * 4 + 2], grad_store[t * 4 + 3]};
                Vec3 cE{0, 0, 0};
                for (int e = 0; e < 6; ++e) {
                    int gid = in.discretize.free_dof[
                        (size_t)in.mesh.edge_tets[(size_t)(t * 6 + e)]];
                    if (gid < 0) continue;
                    cE = vadd(cE, vmul(edge_curl(e, g), mode0.field[(size_t)gid]));
                }
                curlE_per_tet[t] = cE;
            }
            f << "# vtk DataFile Version 2.0\ncavity field\nASCII\n";
            f << "DATASET UNSTRUCTURED_GRID\n";
            f << "POINTS " << in.mesh.nodes.size() << " double\n";
            for (const auto& p : in.mesh.nodes)
                f << p.x << " " << p.y << " " << p.z << "\n";
            int ncells = (int)nt;
            f << "CELLS " << ncells << " " << ncells * 5 << "\n";
            for (size_t t = 0; t < nt; ++t) {
                const auto& tet = in.mesh.tets[t];
                f << "4 " << tet[0] << " " << tet[1] << " " << tet[2] << " " << tet[3] << "\n";
            }
            f << "CELL_TYPES " << ncells << "\n";
            for (int t = 0; t < ncells; ++t) f << "10\n";  // VTK_TETRA = 10
            f << "CELL_DATA " << ncells << "\n";
            f << "VECTORS field_E double\n";
            for (size_t t = 0; t < nt; ++t) {
                const auto& c = curlE_per_tet[t];
                f << c.x << " " << c.y << " " << c.z << "\n";
            }
            res.vtk_path = path;
        }
    }
    // JSON summary
    {
        std::string path = out_dir + "/summary.json";
        std::ofstream f(std::filesystem::u8path(path));
        if (f) {
            f << "{\n  \"modes\": [\n";
            for (size_t i = 0; i < res.modes.size(); ++i) {
                const auto& m = res.modes[i];
                f << "    {\"index\":" << m.index << ",\"label\":\"" << m.label
                   << "\",\"f_Hz\":" << m.f << ",\"Q_total\":" << m.Q_total
                   << ",\"Q_conductor\":" << m.Q_conductor
                   << ",\"Q_dielectric\":" << m.Q_dielectric << "}";
                f << (i + 1 < res.modes.size() ? ",\n" : "\n");
            }
            f << "  ]\n}\n";
            res.json_path = path;
        }
    }
    return res;
}

} // namespace post
} // namespace cavity
