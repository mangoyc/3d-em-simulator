# cli/CMakeLists.txt
# Command-line entry: cavity-orch run <recipe.yaml> [--out DIR]
add_executable(cavity-orch main.cpp)
target_link_libraries(cavity-orch PRIVATE cavity_orch)
