#ifndef CAVITY_PYTHON_EXCEPTION_UTIL_H
#define CAVITY_PYTHON_EXCEPTION_UTIL_H

// Shared C++ exception → Python exception translation for all cavity
// pybind11 submodules. Include this header and call
// register_cavity_exception_translators(m) in each PYBIND11_MODULE.

#include <pybind11/pybind11.h>
#include <stdexcept>

namespace py = pybind11;

/// Register exception translators: C++ → Python mapping.
///   std::invalid_argument → ValueError
///   std::out_of_range     → IndexError
///   std::runtime_error    → RuntimeError
///   other std::exception  → RuntimeError
inline void register_cavity_exception_translators(py::module_& /*m*/) {
    // pybind11 exception translators are registered globally (per interpreter).
    // Order matters: more specific first.

    py::register_exception_translator([](std::exception_ptr p) {
        try {
            if (p) std::rethrow_exception(p);
        } catch (const std::invalid_argument& e) {
            PyErr_SetString(PyExc_ValueError, e.what());
        } catch (const std::out_of_range& e) {
            PyErr_SetString(PyExc_IndexError, e.what());
        } catch (const std::runtime_error& e) {
            PyErr_SetString(PyExc_RuntimeError, e.what());
        } catch (const std::exception& e) {
            PyErr_SetString(PyExc_RuntimeError, e.what());
        }
    });
}

#endif // CAVITY_PYTHON_EXCEPTION_UTIL_H
