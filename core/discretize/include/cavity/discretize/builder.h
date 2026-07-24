#ifndef CAVITY_DISCRETIZE_BUILDER_H
#define CAVITY_DISCRETIZE_BUILDER_H

#include "cavity/discretize/contract.h"

namespace cavity {
namespace discretize {

class Discretizer {
public:
    DiscretizeResult assemble(const DiscretizeInput& in) const;
};

} // namespace discretize
} // namespace cavity

#endif // CAVITY_DISCRETIZE_BUILDER_H
