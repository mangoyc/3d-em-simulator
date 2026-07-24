# python/CMakeLists.txt
# Python bindings (pybind11, BSD). Only built when pybind11 is found.
# Builds 7 submodules as a `cavity` Python package plus the legacy top-level
# module for backward compatibility with `run_recipe`.

find_package(pybind11 QUIET)
if(pybind11_FOUND)
  # -----------------------------------------------------------------------
  # Output directory: build all .pyd/.so into a `cavity/` package directory
  # so that `import cavity.geo` etc. works from the build tree.
  # -----------------------------------------------------------------------
  set(CAVITY_PY_PKG_DIR "${CMAKE_CURRENT_BINARY_DIR}/cavity")
  file(MAKE_DIRECTORY "${CAVITY_PY_PKG_DIR}")

  # Copy __init__.py into the package output directory
  configure_file(
    "${CMAKE_CURRENT_SOURCE_DIR}/../core/python/cavity/__init__.py"
    "${CAVITY_PY_PKG_DIR}/__init__.py"
    COPYONLY
  )

  # -----------------------------------------------------------------------
  # Binding source directory (must be defined before the copy target below)
  # -----------------------------------------------------------------------
  set(BIND_SRC_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../core/python")

  # Sync ALL pure-Python sources (e.g. the high-level facade.py) into the
  # importable package so they ship alongside the compiled .pyd extensions.
  # Runs at build time so edits to facade.py propagate without reconfigure.
  add_custom_target(copy_cavity_py_sources ALL
    COMMAND ${CMAKE_COMMAND} -E copy_directory
            "${BIND_SRC_DIR}/cavity" "${CAVITY_PY_PKG_DIR}"
    COMMENT "Sync cavity Python sources (facade.py, __init__.py) into build package"
  )

  # -----------------------------------------------------------------------
  # Helper macro: add a cavity submodule binding target
  # -----------------------------------------------------------------------
  macro(add_cavity_submodule MOD_NAME BIND_SRC LINK_LIBS)
    pybind11_add_module(py_cavity_${MOD_NAME} "${BIND_SRC_DIR}/${BIND_SRC}")
    target_include_directories(py_cavity_${MOD_NAME} PRIVATE "${BIND_SRC_DIR}")
    target_link_libraries(py_cavity_${MOD_NAME} PRIVATE ${LINK_LIBS})
    set_target_properties(py_cavity_${MOD_NAME} PROPERTIES
      OUTPUT_NAME "${MOD_NAME}"
      LIBRARY_OUTPUT_DIRECTORY "${CAVITY_PY_PKG_DIR}"
      RUNTIME_OUTPUT_DIRECTORY "${CAVITY_PY_PKG_DIR}"
    )
    # Ensure multi-config generators (MSVC) also place output correctly
    foreach(CFG IN ITEMS Debug Release RelWithDebInfo MinSizeRel)
      set_target_properties(py_cavity_${MOD_NAME} PROPERTIES
        LIBRARY_OUTPUT_DIRECTORY_${CFG} "${CAVITY_PY_PKG_DIR}"
        RUNTIME_OUTPUT_DIRECTORY_${CFG} "${CAVITY_PY_PKG_DIR}"
      )
    endforeach()
    # Deploy the built extension into the importable package directory.
    # Multi-config generators (MSVC) otherwise drop it in a per-config
    # subdir (e.g. .../cavity/Release/) while Python imports from .../cavity/,
    # leaving a stale copy loaded. This POST_BUILD copy keeps them in sync.
    add_custom_command(TARGET py_cavity_${MOD_NAME} POST_BUILD
      COMMAND ${CMAKE_COMMAND} -E copy_if_different
        "$<TARGET_FILE:py_cavity_${MOD_NAME}>"
        "${CAVITY_PY_PKG_DIR}/$<TARGET_FILE_NAME:py_cavity_${MOD_NAME}>"
      COMMENT "Deploy py_cavity_${MOD_NAME} -> ${CAVITY_PY_PKG_DIR}"
    )
  endmacro()

  # -----------------------------------------------------------------------
  # 7 submodules
  # -----------------------------------------------------------------------
  add_cavity_submodule(geo        bind_geo.cpp         cavity_geo)
  add_cavity_submodule(mesh_parse bind_mesh_parse.cpp  cavity_mesh_parse)
  add_cavity_submodule(material   bind_material.cpp    cavity_material)
  add_cavity_submodule(discretize bind_discretize.cpp  "cavity_discretize;cavity_mesh_parse;cavity_material")
  add_cavity_submodule(solve      bind_solve.cpp       "cavity_solve;cavity_common")
  add_cavity_submodule(post       bind_post.cpp        "cavity_post;cavity_solve;cavity_discretize;cavity_mesh_parse;cavity_material")
  add_cavity_submodule(verify     bind_verify.cpp      "cavity_verify;cavity_post")

  # -----------------------------------------------------------------------
  # Legacy top-level module: cavity.run_recipe (backward compat)
  # This remains as the flat `cavity` module that exposes run_recipe().
  # It is built as `_cavity_compat` and made available via __init__.py import.
  # -----------------------------------------------------------------------
  pybind11_add_module(cavity_compat bindings.cpp)
  target_link_libraries(cavity_compat PRIVATE cavity_orch pybind11::module)
  set_target_properties(cavity_compat PROPERTIES
    OUTPUT_NAME "_compat"
    LIBRARY_OUTPUT_DIRECTORY "${CAVITY_PY_PKG_DIR}"
    RUNTIME_OUTPUT_DIRECTORY "${CAVITY_PY_PKG_DIR}"
  )
  foreach(CFG IN ITEMS Debug Release RelWithDebInfo MinSizeRel)
    set_target_properties(cavity_compat PROPERTIES
      LIBRARY_OUTPUT_DIRECTORY_${CFG} "${CAVITY_PY_PKG_DIR}"
      RUNTIME_OUTPUT_DIRECTORY_${CFG} "${CAVITY_PY_PKG_DIR}"
    )
  endforeach()
  add_custom_command(TARGET cavity_compat POST_BUILD
    COMMAND ${CMAKE_COMMAND} -E copy_if_different
      "$<TARGET_FILE:cavity_compat>"
      "${CAVITY_PY_PKG_DIR}/$<TARGET_FILE_NAME:cavity_compat>"
    COMMENT "Deploy cavity_compat -> ${CAVITY_PY_PKG_DIR}"
  )

  message(STATUS "[cavity/python] building 7 submodules + compat as package")
else()
  message(STATUS "[cavity/python] pybind11 not found -> skip python bindings")
endif()
