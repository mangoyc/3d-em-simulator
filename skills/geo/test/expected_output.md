# Geo Skill Expected Output

## Input: fixture_box.json

A box geometry with dimensions 30mm × 20mm × 40mm.

## Expected Output Files

### geometry.brep
- Type: OpenCASCADE B-rep text file
- Content: Valid solid box geometry representation
- Non-empty file

### geo_status.json
- Fields:
  - `result`: `"success"` (string, enum: "success" | "failed")
  - `artifacts`: `["geometry.brep"]` (array of strings)
  - `elapsed_s`: positive number (float, >= 0)
- No `error` field when successful

## Contract Validation

- Process exit code: 0
- Output directory contains: `geometry.brep`, `geo_status.json`
- `geo_status.json` → `result == "success"`
- `geometry.brep` → non-empty file
