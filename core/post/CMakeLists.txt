# core/post/CMakeLists.txt
add_library(cavity_post STATIC src/post.cpp)
target_include_directories(cavity_post PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_link_libraries(cavity_post PUBLIC
    cavity_common cavity_solve cavity_discretize cavity_mesh_parse cavity_material)

option(CAVITY_BUILD_TESTS "Build post gtest suite" ON)
if(CAVITY_BUILD_TESTS)
  find_package(GTest QUIET)
  if(GTest_FOUND)
    enable_testing()
    add_executable(post_tests test/test_post.cpp)
    target_link_libraries(post_tests PRIVATE cavity_post GTest::gtest_main)
    add_test(NAME post_tests COMMAND post_tests)
    message(STATUS "[cavity/post] post_tests built")
  else()
    message(STATUS "[cavity/post] GTest not found -> skip tests (mock/spec only)")
  endif()
endif()
