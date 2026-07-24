#ifndef CAVITY_ORCH_H
#define CAVITY_ORCH_H

#include "cavity/orch/contract.h"

namespace cavity {
namespace orch {

class Orchestrator {
public:
    OrchestratorResult run(const RunConfig& cfg);
};

} // namespace orch
} // namespace cavity

#endif // CAVITY_ORCH_H
