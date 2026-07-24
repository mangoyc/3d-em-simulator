# core/orch/CMakeLists.txt
# Pure pipeline orchestrator (no LLM dependency). Drives each skill
# in DAG order, propagates failures, collects artifacts.
add_library(cavity_orch STATIC src/orch.cpp)
target_include_directories(cavity_orch PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_link_libraries(cavity_orch PUBLIC
    cavity_geo cavity_mesh_parse cavity_skills cavity_material
    cavity_discretize cavity_solve cavity_post cavity_verify)

option(CAVITY_BUILD_TESTS "Build orch gtest suite" ON)
if(CAVITY_BUILD_TESTS)
  find_package(GTest QUIET)
  if(GTest_FOUND)
    enable_testing()
    add_executable(orch_tests test/test_orch.cpp)
    target_link_libraries(orch_tests PRIVATE cavity_orch GTest::gtest_main)
    add_test(NAME orch_tests COMMAND orch_tests)
    message(STATUS "[cavity/orch] orch_tests built")
  else()
    message(STATUS "[cavity/orch] GTest not found -> skip tests (mock/spec only)")
  endif()
endif()
