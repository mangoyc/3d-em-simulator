# core/material/CMakeLists.txt
# Pure data library (no external dependencies).
add_library(cavity_material STATIC src/builder.cpp)
target_include_directories(cavity_material PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)

option(CAVITY_BUILD_TESTS "Build material gtest suite" ON)
if(CAVITY_BUILD_TESTS)
  find_package(GTest QUIET)
  if(GTest_FOUND)
    enable_testing()
    add_executable(material_tests test/test_material.cpp)
    target_link_libraries(material_tests PRIVATE cavity_material GTest::gtest_main)
    add_test(NAME material_tests COMMAND material_tests)
    message(STATUS "[cavity/material] material_tests built")
  else()
    message(STATUS "[cavity/material] GTest not found -> skip tests (mock/spec only)")
  endif()
endif()
