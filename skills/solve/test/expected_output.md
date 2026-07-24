# Solve Skill Expected Output

## Input: fixture_basic.json

Solves a generalized eigenvalue problem Ax = λBx for the first 6 modes,
given 36 degrees of freedom.

## Expected Output Files

### modes.json
- Type: JSON
- Fields:
  - `modes`: array of mode objects, each containing:
    - `index`: integer (0-based mode index)
    - `omega`: number (angular frequency, rad/s)
    - `f`: number (frequency, Hz; f = omega / (2π))
    - `field`: array of numbers (eigenvector, length == ndof)

### solve_status.json
- Fields:
  - `result`: `"success"` (string, enum: "success" | "failed")
  - `artifacts`: `["modes.json"]` (array of strings)
  - `elapsed_s`: positive number (float, >= 0)

## Contract Validation

- Process exit code: 0
- Output directory contains: `modes.json`, `solve_status.json`
- `solve_status.json` → `result == "success"`
- `modes.json` → contains `modes` array with up to 6 entries
- Each mode has `index`, `omega`, `f`, `field` fields
- `field` length equals `ndof` (36)
- Modes are ordered by ascending frequency
