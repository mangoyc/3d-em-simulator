#include "cavity/mesh_parse/parser.h"

#include <fstream>
#include <sstream>
#include <algorithm>
#include <filesystem>

namespace cavity {
namespace mesh_parse {

namespace {
std::vector<std::string> split_ws(const std::string& s) {
    std::vector<std::string> out;
    std::istringstream iss(s);
    std::string w;
    while (iss >> w) out.push_back(w);
    return out;
}

// return global id of edge (a,b); create it if new. edges flat in `en`.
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

MeshParseResult MeshParser::parse(const std::string& msh_path) {
    MeshParseResult res;
    // Convert UTF-8 string to filesystem::path (handles Unicode on Windows)
    std::filesystem::path fspath = std::filesystem::u8path(msh_path);
    std::ifstream f(fspath);
    if (!f) { res.error = "cannot open " + msh_path; return res; }

    std::string line;
    enum Section { NONE, NODES, ELEMENTS } sec = NONE;
    int n_nodes = 0, n_elems = 0;
    int nodes_read = 0, elems_read = 0;

    while (std::getline(f, line)) {
        if (line.find("$MeshFormat") != std::string::npos) {
            std::getline(f, line); // version / format line
            continue;
        }
        if (line.find("$Nodes") != std::string::npos)      { sec = NODES;     continue; }
        if (line.find("$EndNodes") != std::string::npos)    { sec = NONE;      continue; }
        if (line.find("$Elements") != std::string::npos)  { sec = ELEMENTS; continue; }
        if (line.find("$EndElements") != std::string::npos) { sec = NONE;      continue; }
        if (sec == NONE) continue;

        auto tk = split_ws(line);
        if (tk.empty()) continue;

        if (sec == NODES) {
            if (n_nodes == 0) {
                // First line in $Nodes section is the node count
                n_nodes = std::stoi(tk[0]);
                res.mesh.nodes.resize((size_t)n_nodes);
                continue;
            }
            if (nodes_read >= n_nodes) continue;
            int id = std::stoi(tk[0]);
            if (id < 1 || id > n_nodes || tk.size() < 4) { ++nodes_read; continue; }
            res.mesh.nodes[(size_t)(id - 1)] =
                common::Vec3{ std::stod(tk[1]), std::stod(tk[2]), std::stod(tk[3]) };
            ++nodes_read;
        } else { // ELEMENTS
            if (n_elems == 0) {
                // First line in $Elements section is the element count
                n_elems = std::stoi(tk[0]);
                continue;
            }
            if (elems_read >= n_elems) continue;
            if (tk.size() < 3) { ++elems_read; continue; }
            int etype = std::stoi(tk[1]);
            if (etype != 4) { ++elems_read; continue; } // only tetrahedra
            int ntags = std::stoi(tk[2]);
            int base = 3 + ntags; // first node column
            if ((int)tk.size() < base + 4) { ++elems_read; continue; }
            std::array<int, 4> tet;
            for (int k = 0; k < 4; ++k)
                tet[(size_t)k] = std::stoi(tk[(size_t)(base + k)]) - 1; // 0-based
            res.mesh.tets.push_back(tet);
            ++elems_read;
        }
    }

    // derive unique edges from tets
    static const int tet_edges[6][2] = {
        {0, 1}, {1, 2}, {2, 0}, {0, 3}, {1, 3}, {2, 3}
    };
    std::vector<int>& en = res.mesh.edge_nodes;
    std::vector<int>& et = res.mesh.edge_tets;
    et.resize(res.mesh.tets.size() * 6);
    for (size_t t = 0; t < res.mesh.tets.size(); ++t) {
        for (int e = 0; e < 6; ++e) {
            int a = res.mesh.tets[t][(size_t)tet_edges[e][0]];
            int b = res.mesh.tets[t][(size_t)tet_edges[e][1]];
            et[(size_t)(t * 6 + e)] = edge_id(a, b, en);
        }
    }
    res.mesh.edges.resize(en.size() / 2);
    for (size_t e = 0; e < en.size(); e += 2)
        res.mesh.edges[(size_t)(e / 2)] = { en[e], en[e + 1] };

    res.ok = !res.mesh.nodes.empty() && !res.mesh.tets.empty();
    return res;
}

} // namespace mesh_parse
} // namespace cavity
