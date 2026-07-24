# core/discretize/CMakeLists.txt
# Nedelec (Whitney) edge-element assembler. Self-contained reference
# path (no SLEPc needed); SLEPc is only used by the solve skill.
add_library(cavity_discretize STATIC src/builder.cpp)
target_include_directories(cavity_discretize PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_link_libraries(cavity_discretize PUBLIC cavity_common cavity_mesh_parse cavity_material)

option(CAVITY_BUILD_TESTS "Build discretize gtest suite" ON)
if(CAVITY_BUILD_TESTS)
  find_package(GTest QUIET)
  if(GTest_FOUND)
    enable_testing()
    add_executable(discretize_tests test/test_discretize.cpp)
    target_link_libraries(discretize_tests PRIVATE cavity_discretize cavity_solve GTest::gtest_main)
    add_test(NAME discretize_tests COMMAND discretize_tests)
    message(STATUS "[cavity/discretize] discretize_tests built")
  else()
    message(STATUS "[cavity/discretize] GTest not found -> skip tests (mock/spec only)")
  endif()
endif()
