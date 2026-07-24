# Material Skill Expected Output

## Input: fixture_default.json

Empty object — uses all default material parameters:
- epsilon_r = 1.0 (vacuum)
- mu_r = 1.0 (vacuum)
- sigma_wall = 58000000.0 S/m (copper)
- tandelta = 0.0 (lossless dielectric)

## Expected Output Files

### material.json
- Type: JSON
- Fields:
  - `cavity_default`: object
    - `epsilon_r`: number (1.0)
    - `mu_r`: number (1.0)
    - `sigma`: number (0.0 for cavity interior)
    - `tandelta`: number (0.0)
    - `is_pec`: boolean (false)
  - `wall_default`: object
    - `epsilon_r`: number
    - `mu_r`: number
    - `sigma`: number (58000000.0)
    - `tandelta`: number
    - `is_pec`: boolean (true)
  - `by_id`: array of material objects (at least 1 entry for region 0)

### material_status.json
- Fields:
  - `result`: `"success"` (string, enum: "success" | "failed")
  - `artifacts`: `["material.json"]` (array of strings)
  - `elapsed_s`: positive number (float, >= 0)

## Contract Validation

- Process exit code: 0
- Output directory contains: `material.json`, `material_status.json`
- `material_status.json` → `result == "success"`
- `material.json` → contains `cavity_default`, `wall_default`, `by_id` fields
- `cavity_default.epsilon_r` == 1.0
- `cavity_default.mu_r` == 1.0
- `wall_default.is_pec` == true
