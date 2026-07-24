---
name: "material"
description: "Material library builder for electromagnetic cavity simulation"
version: "0.1.0"
allowed-tools:
  - Read
  - Write
metadata:
  author: "cavity-team"
  license: "BSD-3-Clause"
---

# Material Skill

Material library builder for electromagnetic cavity simulation — creates material definitions with permittivity, permeability, conductivity, and loss tangent for cavity and wall regions.

## Capabilities

- **Default material library**: Generates a standard library with vacuum cavity interior and PEC (copper-like) walls.
- **Custom overrides**: Accepts user-specified relative permittivity, permeability, wall conductivity, and dielectric loss tangent to override defaults.

## Input Parameters

The skill accepts a JSON input file with the following optional fields (all have defaults):

| Parameter    | Type   | Default      | Description                               |
|--------------|--------|--------------|-------------------------------------------|
| `epsilon_r`  | number | 1.0          | Relative permittivity of cavity (> 0)     |
| `mu_r`       | number | 1.0          | Relative permeability of cavity (> 0)     |
| `sigma_wall` | number | 58000000.0   | Wall conductivity in S/m (≥ 0)            |
| `tandelta`   | number | 0.0          | Dielectric loss tangent (≥ 0)             |

### Example Input (defaults — vacuum cavity, PEC walls)

```json
{}
```

### Example Input (custom dielectric)

```json
{
  "epsilon_r": 2.1,
  "mu_r": 1.0,
  "sigma_wall": 58000000.0,
  "tandelta": 0.001
}
```

## Output Artifacts

| File                   | Format | Description                              |
|------------------------|--------|------------------------------------------|
| `material.json`        | JSON   | Material library with cavity and wall definitions |
| `material_status.json` | JSON   | Execution status                         |

### material.json Structure

```json
{
  "cavity_default": {
    "epsilon_r": 1.0,
    "mu_r": 1.0,
    "sigma": 0.0,
    "tandelta": 0.0,
    "is_pec": false
  },
  "wall_default": {
    "epsilon_r": 1.0,
    "mu_r": 1.0,
    "sigma": 58000000.0,
    "tandelta": 0.0,
    "is_pec": true
  },
  "by_id": [
    {
      "epsilon_r": 1.0,
      "mu_r": 1.0,
      "sigma": 0.0,
      "tandelta": 0.0,
      "is_pec": false
    }
  ]
}
```

## How to Run

```bash
python scripts/run_material.py <input.json> <run_dir>
```

Where:
- `<input.json>` — path to the JSON input file (can be empty `{}` for defaults)
- `<run_dir>` — directory where output artifacts will be written

## Dependencies

- `cavity.material` pybind11 module (C++ material core)
