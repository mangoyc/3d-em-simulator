# Post Skill Expected Output

## Input: fixture_basic.json

Post-processes solve results to produce field visualization and mode summary
with Q factors.

## Expected Output Files

### field.vtk
- Type: VTK legacy format (ASCII or binary)
- Content: Electric field distribution on the mesh for each mode
- Non-empty file

### post_summary.json
- Type: JSON
- Fields:
  - `modes`: array of mode report objects, each containing:
    - `index`: integer (mode index)
    - `f`: number (frequency, Hz)
    - `Q_total`: number (total Q factor, > 0)
    - `Q_conductor`: number (conductor Q factor, > 0)
    - `Q_dielectric`: number (dielectric Q factor, > 0 or Infinity for lossless)
    - `label`: string (mode label, e.g., "TE101")

### post_status.json
- Fields:
  - `result`: `"success"` (string, enum: "success" | "failed")
  - `artifacts`: `["field.vtk", "post_summary.json"]` (array of strings)
  - `elapsed_s`: positive number (float, >= 0)

## Contract Validation

- Process exit code: 0
- Output directory contains: `field.vtk`, `post_summary.json`, `post_status.json`
- `post_status.json` → `result == "success"`
- `post_summary.json` → contains `modes` array
- Each mode has `index`, `f`, `Q_total`, `Q_conductor`, `Q_dielectric`, `label`
- `field.vtk` → non-empty file
