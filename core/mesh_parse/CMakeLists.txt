# core/mesh_parse/CMakeLists.txt
# Self-contained .msh parser + reference box mesher. Does NOT link
# libgmsh (GPL isolation, NFR4).
add_library(cavity_mesh_parse STATIC src/parser.cpp src/box_mesh.cpp)
target_include_directories(cavity_mesh_parse PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_link_libraries(cavity_mesh_parse PUBLIC cavity_common)

option(CAVITY_BUILD_TESTS "Build mesh_parse gtest suite" ON)
if(CAVITY_BUILD_TESTS)
  find_package(GTest QUIET)
  if(GTest_FOUND)
    enable_testing()
    add_executable(mesh_parse_tests test/test_mesh_parse.cpp test/test_box_mesh.cpp)
    target_link_libraries(mesh_parse_tests PRIVATE cavity_mesh_parse GTest::gtest_main)
    configure_file(test/sample_tet.msh ${CMAKE_CURRENT_BINARY_DIR}/sample_tet.msh COPYONLY)
    add_test(NAME mesh_parse_tests COMMAND mesh_parse_tests)
    message(STATUS "[cavity/mesh_parse] mesh_parse_tests built")
  else()
    message(STATUS "[cavity/mesh_parse] GTest not found -> skip tests (mock/spec only)")
  endif()
endif()
