#include "cavity/mesh_parse/box_mesh.h"
#include <gtest/gtest.h>

namespace cavity {
namespace mesh_parse {

// 1x1x1 brick -> 8 nodes, 6 tets.
// NOTE: the box mesher splits each hex cell into 6 tets sharing the main
// space diagonal (consistent Kuhn triangulation). Those tets carry NOT only
// the 12 axis-aligned cube edges but also the main diagonal + face diagonals,
// so the unique edge count for a single cube is 19, not 12.
TEST(BoxMeshTest, UnitCube) {
    BoxMeshSpec spec{1.0, 1.0, 1.0, 1, 1, 1};
    Mesh m = generate_box_mesh(spec);
    EXPECT_EQ(m.nodes.size(), 8u);
    EXPECT_EQ(m.tets.size(), 6u);
    EXPECT_EQ(m.edges.size(), 19u);
    // each tet has 6 edges in edge_tets
    EXPECT_EQ(m.edge_tets.size(), 6u * 6u);
}

// 2x2x2 -> 27 nodes, 48 tets, 98 unique edges (axes + diagonals).
TEST(BoxMeshTest, TwoByTwo) {
    BoxMeshSpec spec{1.0, 1.0, 1.0, 2, 2, 2};
    Mesh m = generate_box_mesh(spec);
    EXPECT_EQ(m.nodes.size(), 27u);
    EXPECT_EQ(m.tets.size(), 48u);
    EXPECT_EQ(m.edges.size(), 98u);
}

} // namespace mesh_parse
} // namespace cavity
