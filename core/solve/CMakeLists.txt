# core/solve/CMakeLists.txt
# Reference eigen solver (self-contained, no SLEPc) + optional SLEPc path.
add_library(cavity_solve STATIC src/solver.cpp)
target_include_directories(cavity_solve PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_link_libraries(cavity_solve PUBLIC cavity_common)

# SLEPc (BSD) is the production path for large meshes. Linked only when
# found, so the core still compiles without it (reference solver covers it).
find_package(SLEPc QUIET)
find_package(PETSc QUIET)
if(SLEPc_FOUND AND PETSc_FOUND)
  target_sources(cavity_solve PRIVATE src/solver_slepc.cpp)
  target_include_directories(cavity_solve PRIVATE ${SLEPc_INCLUDE_DIRS} ${PETSc_INCLUDE_DIRS})
  target_link_libraries(cavity_solve PRIVATE ${SLEPc_LIBRARIES} ${PETSc_LIBRARIES})
  target_compile_definitions(cavity_solve PRIVATE CAVITY_SOLVE_SLEPC)
  message(STATUS "[cavity/solve] SLEPc found -> production eigen path enabled")
else()
  message(STATUS "[cavity/solve] SLEPc NOT found -> reference solver only")
endif()

option(CAVITY_BUILD_TESTS "Build solve gtest suite" ON)
if(CAVITY_BUILD_TESTS)
  find_package(GTest QUIET)
  if(GTest_FOUND)
    enable_testing()
    add_executable(solve_tests test/test_solve.cpp)
    target_link_libraries(solve_tests PRIVATE cavity_solve GTest::gtest_main)
    add_test(NAME solve_tests COMMAND solve_tests)
    message(STATUS "[cavity/solve] solve_tests built")
  else()
    message(STATUS "[cavity/solve] GTest not found -> skip tests (mock/spec only)")
  endif()
endif()
