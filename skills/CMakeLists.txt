# skills/CMakeLists.txt
# Skill adapters (CORE / CLI). The mesh adapter shells out to the
# gmsh CLI (GPL boundary) but falls back to the reference box mesher.
add_library(cavity_skills STATIC adapters.cpp)
target_include_directories(cavity_skills PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_link_libraries(cavity_skills PUBLIC cavity_mesh_parse cavity_common)

option(CAVITY_BUILD_TESTS "Build skills gtest suite" ON)
if(CAVITY_BUILD_TESTS)
  find_package(GTest QUIET)
  if(GTest_FOUND)
    enable_testing()
    add_executable(skills_tests test/test_adapters.cpp)
    target_link_libraries(skills_tests PRIVATE
        cavity_skills cavity_mesh_parse GTest::gtest_main)
    add_test(NAME skills_tests COMMAND skills_tests)
    message(STATUS "[cavity/skills] skills_tests built")
  else()
    message(STATUS "[cavity/skills] GTest not found -> skip skills_tests")
  endif()
endif()
