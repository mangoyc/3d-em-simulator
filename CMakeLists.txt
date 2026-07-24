cmake_minimum_required(VERSION 3.20)
project(cavity VERSION 0.1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

message(STATUS "[cavity] configuring skeleton (Phase 0..8)")
message(STATUS "[cavity] OCCT_DIR  = $ENV{OCCT_DIR}")
message(STATUS "[cavity] PETSC_DIR = $ENV{PETSC_DIR}")
message(STATUS "[cavity] SLEPC_DIR = $ENV{SLEPC_DIR}")

# Global test toggle. Each skill honors this in its own CMakeLists.
option(CAVITY_BUILD_TESTS "Build gtest suites" ON)
if(CAVITY_BUILD_TESTS)
  enable_testing()
endif()

# ---------------------------------------------------------------------------
# core  (BSD / LGPL-friendly; no GPL library is linked here)
# ---------------------------------------------------------------------------
add_subdirectory(core/common)       # math + reference inverse-iteration solver
add_subdirectory(core/geo)         # Phase 1 (geometry; OCCT optional)
add_subdirectory(core/mesh_parse)   # Phase 2 (.msh parser + reference box mesher)
add_subdirectory(core/material)      # Phase 3 (materials)
add_subdirectory(core/discretize)    # Phase 4 (Nedelec edge-element assembly)
add_subdirectory(core/solve)         # Phase 5 (reference + optional SLEPc)
add_subdirectory(core/post)          # Phase 6 (Q, field/VTK/JSON export)
add_subdirectory(core/verify)        # Phase 7 (analytic benchmark + gate)
add_subdirectory(core/orch)          # orchestrator (DAG pipeline)

# ---------------------------------------------------------------------------
# skill adapters (CORE / GPL-CLI boundary)
# ---------------------------------------------------------------------------
add_subdirectory(skills)

# ---------------------------------------------------------------------------
# entry points (CLI / Python API)
# ---------------------------------------------------------------------------
add_subdirectory(cli)
add_subdirectory(python)

# All heavy deps (OCCT/SLEPc/PETSc/gmsh) are OPTIONAL via find_package(... QUIET)
# or the gmsh CLI. With none present, the whole tree still configures and
# the self-contained reference path (analytic geo + reference mesher +
# reference inverse-iteration solver) compiles and runs headless.
message(STATUS "[cavity] configure done (reference paths active; heavy deps optional)")
