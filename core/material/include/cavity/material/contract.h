#ifndef CAVITY_MATERIAL_CONTRACT_H
#define CAVITY_MATERIAL_CONTRACT_H

#include <string>
#include <vector>

namespace cavity {
namespace material {

// Material parameters (FR3).
struct Material {
    double epsilon_r = 1.0;  // relative permittivity
    double mu_r       = 1.0;  // relative permeability
    double sigma     = 0.0;  // S/m  (PEC wall -> very large; vacuum -> 0)
    double tandelta  = 0.0;  // dielectric loss tangent
    bool   is_pec    = false;
};

// Region id -> material. Index 0 reserved for the cavity (vacuum default).
struct MaterialLibrary {
    std::vector<Material> by_id;  // index = region id
    Material cavity_default;            // vacuum
    Material wall_default;              // PEC
};

struct MaterialLibResult {
    bool ok = false;
    MaterialLibrary lib;
    std::string error;
};

} // namespace material
} // namespace cavity

#endif // CAVITY_MATERIAL_CONTRACT_H
