# Verify Skill Expected Output

## Input: fixture_te101.json

Verifies simulation results against the TE₁₀₁ rectangular cavity analytic solution.
Tolerance: 0.1% relative error.

Analytic formula:
  f_TE101 = (c / 2) × √[(m/a)² + (n/b)² + (p/d)²]
  where m=1, n=0, p=1 for TE₁₀₁, c = 299792458 m/s

For a=0.03m, b=0.02m, d=0.04m:
  f_TE101 ≈ 6.25 GHz (approximate)

## Expected Output Files

### verify_report.json
- Type: JSON
- Fields:
  - `gate_pass`: boolean (true if all checks pass within tolerance)
  - `benchmark`: string (benchmark name, "TE101_rectangular")
  - `tol_pct`: number (tolerance in percent, 0.1)
  - `checks`: array of check objects, each containing:
    - `mode`: string (mode designation, "TE101")
    - `index`: integer (mode index in simulation results)
    - `f_computed`: number (computed frequency, Hz)
    - `f_analytic`: number (analytic frequency, Hz)
    - `error_pct`: number (relative error in percent)
    - `pass`: boolean (true if error_pct < tol_pct)

### verify_status.json
- Fields:
  - `result`: `"success"` (string, enum: "success" | "failed")
  - `artifacts`: `["verify_report.json"]` (array of strings)
  - `elapsed_s`: positive number (float, >= 0)

## Contract Validation

- Process exit code: 0
- Output directory contains: `verify_report.json`, `verify_status.json`
- `verify_status.json` → `result == "success"`
- `verify_report.json` → contains `gate_pass`, `benchmark`, `tol_pct`, `checks`
- Each check has `mode`, `index`, `f_computed`, `f_analytic`, `error_pct`, `pass`
- `gate_pass == true` implies all checks have `error_pct < tol_pct`
