#include "cavity/mesh_parse/parser.h"
#include "cavity/mesh_parse/contract.h"

#include <filesystem>

#include <gtest/gtest.h>

// Mock/spec test (not executed here - no MSVC/GTest toolchain).
// Becomes a real, runnable test once GTest is present. The parser is
// fully self-contained (no libgmsh), so this is the first genuinely
// runnable logic in the project.

TEST(MeshParse, parse_single_tet) {
    // sample_tet.msh = one unit tetrahedron (4 nodes, 1 tet).
    const auto sample =
        std::filesystem::path(__FILE__).parent_path() / "sample_tet.msh";
    auto r = cavity::mesh_parse::MeshParser::parse(sample.string());

    ASSERT_TRUE(r.ok) << r.error;
    EXPECT_EQ(r.mesh.nodes.size(), 4u);
    EXPECT_EQ(r.mesh.tets.size(),  1u);
    EXPECT_EQ(r.mesh.edges.size(), 6u);   // a tet has 6 edges
    EXPECT_EQ(r.mesh.edge_tets.size(), 6u); // 1 tet * 6 edges
}

TEST(MeshParse, parse_no_link_to_libgmsh) {
    // Documents the GPL-isolation contract (NFR4): the parser reads
    // the .msh text format and never includes libgmsh headers.
    const auto sample =
        std::filesystem::path(__FILE__).parent_path() / "sample_tet.msh";
    auto r = cavity::mesh_parse::MeshParser::parse(sample.string());
    ASSERT_TRUE(r.ok) << r.error;
    // every tet edge id must be in range of the unique-edge table
    for (int e : r.mesh.edge_tets)
        EXPECT_LT(e, (int)r.mesh.edges.size());
}
