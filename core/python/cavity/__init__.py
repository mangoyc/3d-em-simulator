"""cavity - 3D cavity eigenmode FEM solver Python bindings.

This package exposes 7 submodules corresponding to the C++ core modules:
  cavity.geo         - Geometry builder (parametric box/cylinder, STEP import)
  cavity.mesh_parse  - Mesh parser (.msh) and reference box mesher
  cavity.material    - Material library builder
  cavity.discretize  - FEM matrix assembly (Nedelec edge elements)
  cavity.solve       - Eigenvalue solver (reference + optional SLEPc)
  cavity.post        - Post-processing (Q factors, VTK/JSON export)
  cavity.verify      - Analytic benchmark verification

Each submodule is a compiled pybind11 extension that calls the C++ core
with full IEEE 754 double precision. C++ exceptions are mapped to Python
exceptions (ValueError, RuntimeError, IndexError).

High-level facade (PyAEDT-style onboarding)::

    from cavity import CavityDesign
    d = CavityDesign("my_cavity")
    d.modeler.add_box(w=0.03, h=0.02, d=0.04)
    d.mesh(nx=8, ny=6, nz=12)
    d.setup(n_modes=6)
    d.analyze()
    for m in d.solution.modes:
        print(m.index, m.f, m.Q_total)
    print(d.verify(mode="TE101", a=0.03, b=0.02, d=0.04, tol_pct=0.1).gate_pass)
"""

__version__ = "0.1.0"

# Lazy imports - submodules are loaded on first access.
# Users import them directly: `import cavity.geo`, `from cavity.solve import solve`

# Backward compatibility: expose run_recipe at package level.
# The _compat module is the renamed legacy bindings.cpp.
try:
    from cavity._compat import run_recipe  # noqa: F401
except ImportError:
    # _compat module not built (e.g. cavity_orch not linked) - skip silently.
    pass

# High-level facade. Imported with a guarded try so that `import cavity` still
# succeeds even when the native extensions are not yet built in this session.
try:
    from cavity.facade import CavityDesign  # noqa: F401
except ImportError:
    # facade.py is pure Python, so this should only fail if the file is absent.
    pass
