# core/geo/CMakeLists.txt
# Builds cavity_geo (analytic bbox now; OCCT-linked B-rep deferred) + gtest suite.
# NOTE: tests are mock/spec in this environment (no MSVC/OCCT toolchain to
# compile+run). They become real, runnable cases once Phase-0 deps exist.

add_library(cavity_geo STATIC src/builder.cpp)
target_include_directories(cavity_geo PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)

# OCCT (LGPL, linkable) is required for the native B-rep writer /
# STEP reader. The analytic bbox path compiles without it; the deferred
# OCCT implementation lands when OCCT_DIR is set.
find_package(OpenCASCADE QUIET)
if(OpenCASCADE_FOUND)
  # OCCT 7.x ships an IMPORTED target OpenCASCADE::OpenCASCADE that
  # already carries its include dirs + libraries. Prefer it over the
  # legacy ${OpenCASCADE_INCLUDE_DIR} / ${OpenCASCADE_LIBRARIES}
  # variables (which are not always set by modern OCCT configs).
  if(TARGET OpenCASCADE::OpenCASCADE)
    target_link_libraries(cavity_geo PRIVATE OpenCASCADE::OpenCASCADE)
  else()
    target_include_directories(cavity_geo PRIVATE ${OpenCASCADE_INCLUDE_DIR})
    target_link_libraries(cavity_geo PRIVATE ${OpenCASCADE_LIBRARIES})
  endif()
  target_compile_definitions(cavity_geo PRIVATE CAVITY_GEO_OCCT)
  message(STATUS "[cavity/geo] OpenCASCADE found -> native B-rep enabled")
else()
  message(STATUS "[cavity/geo] OpenCASCADE NOT found -> analytic bbox only (mock B-rep)")
endif()

option(CAVITY_BUILD_TESTS "Build geo gtest suite" ON)
if(CAVITY_BUILD_TESTS)
  find_package(GTest QUIET)
  if(GTest_FOUND)
    enable_testing()
    add_executable(geo_tests test/test_geo.cpp)
    target_link_libraries(geo_tests PRIVATE cavity_geo GTest::gtest_main)
    add_test(NAME geo_tests COMMAND geo_tests)
    message(STATUS "[cavity/geo] geo_tests built")
  else()
    message(STATUS "[cavity/geo] GTest not found -> skip geo_tests (mock/spec only)")
  endif()
endif()
