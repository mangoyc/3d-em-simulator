# core/common/CMakeLists.txt
# Self-contained math/matrix utilities (no external deps).
add_library(cavity_common STATIC src/matrix.cpp)
target_include_directories(cavity_common PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)

option(CAVITY_BUILD_TESTS "Build common gtest suite" ON)
if(CAVITY_BUILD_TESTS)
  find_package(GTest QUIET)
  if(GTest_FOUND)
    enable_testing()
    add_executable(common_tests test/test_matrix.cpp)
    target_link_libraries(common_tests PRIVATE cavity_common GTest::gtest_main)
    add_test(NAME common_tests COMMAND common_tests)
    message(STATUS "[cavity/common] common_tests built")
  else()
    message(STATUS "[cavity/common] GTest not found -> skip tests")
  endif()
endif()
