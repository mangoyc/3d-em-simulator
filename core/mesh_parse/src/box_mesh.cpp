#include "cavity/mesh_parse/box_mesh.h"

#include <vector>
#include <array>
#include <cmath>
#include <algorithm>

namespace cavity {
namespace mesh_parse {

namespace {
int edge_id(int a, int b, std::vector<int>& en) {
    if (a > b) std::swap(a, b);
    for (size_t e = 0; e < en.size(); e += 2)
        if (en[e] == a && en[e + 1] == b) return (int)(e / 2);
    int id = (int)(en.size() / 2);
    en.push_back(a);
    en.push_back(b);
    return id;
}
} // namespace

Mesh generate_box_mesh(const BoxMeshSpec& spec) {
    Mesh m;
    const int nx = std::max(1, spec.nx);
    const int ny = std::max(1, spec.ny);
    const int nz = std::max(1, spec.nz);
    const int nx1 = nx + 1, ny1 = ny + 1, nz1 = nz + 1;

    // nodes
    m.nodes.resize((size_t)nx1 * ny1 * nz1);
    for (int i = 0; i < nx1; ++i)
        for (int j = 0; j < ny1; ++j)
            for (int k = 0; k < nz1; ++k) {
                int id = (i * ny1 + j) * nz1 + k;
                m.nodes[(size_t)id] = common::Vec3{
                    spec.w * i / nx, spec.h * j / ny, spec.d * k / nz};
            }

    auto node = [&](int i, int j, int k) -> int {
        return (i * ny1 + j) * nz1 + k;
    };

    static const int TET6[6][4] = {
        {0,1,2,6}, {0,2,3,6}, {0,3,7,6},
        {0,7,4,6}, {0,4,5,6}, {0,5,1,6}
    };

    for (int i = 0; i < nx; ++i)
        for (int j = 0; j < ny; ++j)
            for (int k = 0; k < nz; ++k) {
                int c[8] = {
                    node(i,   j,   k),   node(i+1, j,   k),
                    node(i+1, j+1, k),   node(i,   j+1, k),
                    node(i,   j,   k+1), node(i+1, j,   k+1),
                    node(i+1, j+1, k+1), node(i,   j+1, k+1)
                };
                for (int t = 0; t < 6; ++t)
                    m.tets.push_back({c[TET6[t][0]], c[TET6[t][1]],
                                     c[TET6[t][2]], c[TET6[t][3]]});
            }

    // derive unique edges + per-tet 6-edge mapping (same as .msh parser)
    static const int TET_EDGES[6][2] = {
        {0,1}, {1,2}, {2,0}, {0,3}, {1,3}, {2,3}
    };
    std::vector<int> en;
    m.edge_tets.resize(m.tets.size() * 6);
    for (size_t t = 0; t < m.tets.size(); ++t) {
        for (int e = 0; e < 6; ++e) {
            int a = m.tets[t][(size_t)TET_EDGES[e][0]];
            int b = m.tets[t][(size_t)TET_EDGES[e][1]];
            m.edge_tets[(size_t)(t * 6 + e)] = edge_id(a, b, en);
        }
    }
    m.edges.resize(en.size() / 2);
    for (size_t e = 0; e < en.size(); e += 2)
        m.edges[(size_t)(e / 2)] = {en[e], en[e + 1]};

    // keep both edge representations in sync (parser.cpp does the same)
    m.edge_nodes = en;

    return m;
}

} // namespace mesh_parse
} // namespace cavity
