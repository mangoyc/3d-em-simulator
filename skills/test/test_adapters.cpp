#include "skills/adapters.h"
#include "cavity/mesh_parse/box_mesh.h"

#include <gtest/gtest.h>

namespace cavity {
namespace skills {

// --- Gap 8: mesh adapter falls back to the reference box mesher ----
// With no gmsh path the GPL CLI must NOT be attempted; the
// dependency-free reference mesher should still yield a valid mesh.
TEST(SkillsAdapter, RunMeshFallsBackToReference) {
    mesh_parse::BoxMeshSpec spec{0.03, 0.02, 0.04, 2, 1, 1};
    SkillStatus st;
    auto m = run_mesh(spec, "" /*gmsh_path*/, "work_adapter_test/mesh.msh", st);
    EXPECT_TRUE(st.ok) << st.error;
    EXPECT_EQ(m.nodes.size(), 3u * 2u * 2u);     // (2+1)*(1+1)*(1+1)
    EXPECT_EQ(m.tets.size(), 2u * 1u * 1u * 6u);  // 2 cells * 6 tets
    EXPECT_FALSE(m.edges.empty());
}

// When gmsh is requested but not present, the adapter must fall
// back gracefully (no crash, valid reference mesh) rather than
// report success on a missing .msh.
TEST(SkillsAdapter, RunMeshFallsBackWhenGmshMissing) {
    mesh_parse::BoxMeshSpec spec{0.03, 0.02, 0.04, 2, 1, 1};
    SkillStatus st;
    auto m = run_mesh(spec, "/nonexistent/gmsh.exe", "work_adapter_test/mesh2.msh", st);
    EXPECT_TRUE(st.ok) << st.error;
    EXPECT_EQ(m.tets.size(), 12u);
}

} // namespace skills
} // namespace cavity
