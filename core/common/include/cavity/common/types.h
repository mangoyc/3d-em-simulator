#ifndef CAVITY_COMMON_TYPES_H
#define CAVITY_COMMON_TYPES_H

#include <vector>
#include <complex>

namespace cavity {
namespace common {

struct Vec3 { double x = 0, y = 0, z = 0; };
using Cmplx = std::complex<double>;

} // namespace common
} // namespace cavity

#endif // CAVITY_COMMON_TYPES_H
