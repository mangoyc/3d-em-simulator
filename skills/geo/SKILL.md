---
name: "geo"
description: "3D cavity geometry builder - creates B-rep from parametric spec or STEP import"
version: "0.1.0"
allowed-tools:
  - Read
  - Write
metadata:
  author: "cavity-team"
  license: "BSD-3-Clause"
---

# Geo Skill

3D cavity geometry builder — creates B-rep solid from parametric specification or STEP file import.

## Capabilities

- **Parametric box geometry**: Creates a rectangular cavity B-rep from width, height, and depth parameters.
- **Parametric cylinder geometry**: Creates a cylindrical cavity B-rep from radius and height parameters.
- **STEP import**: Imports an existing STEP/IGES file and produces a B-rep with bounding box information.

## Input Parameters

The skill accepts a JSON input file with the following fields:

| Parameter   | Type   | Required          | Description                        |
|-------------|--------|-------------------|------------------------------------|
| `type`      | string | always            | One of: `"box"`, `"cylinder"`, `"step"` |
| `w`         | number | when type=box     | Width in meters (> 0)              |
| `h`         | number | when type=box/cyl | Height in meters (> 0)             |
| `d`         | number | when type=box     | Depth in meters (> 0)              |
| `r`         | number | when type=cylinder| Radius in meters (> 0)             |
| `step_path` | string | when type=step    | Path to STEP/IGES file             |

### Example Input (box)

```json
{
  "type": "box",
  "w": 0.03,
  "h": 0.02,
  "d": 0.04
}
```

### Example Input (cylinder)

```json
{
  "type": "cylinder",
  "r": 0.015,
  "h": 0.05
}
```

### Example Input (STEP import)

```json
{
  "type": "step",
  "step_path": "/path/to/cavity.step"
}
```

## Output Artifacts

| File              | Format | Description                              |
|-------------------|--------|------------------------------------------|
| `geometry.brep`   | BREP   | OpenCASCADE B-rep solid file             |
| `geo_status.json` | JSON   | Execution status with bounding box info  |

The status JSON includes:
- `result`: `"success"` or `"failed"`
- `artifacts`: list of output file paths
- `elapsed_s`: execution time in seconds
- `bbox`: bounding box `{min: {x,y,z}, max: {x,y,z}}`
- `vertex_count`: number of vertices in the B-rep
- `face_count`: number of faces in the B-rep

## How to Run

```bash
python scripts/run_geo.py <input.json> <run_dir>
```

Where:
- `<input.json>` — path to the JSON input file conforming to the input contract
- `<run_dir>` — directory where output artifacts will be written

## Dependencies

- `cavity.geo` pybind11 module (C++ geometry core)
- OpenCASCADE (optional, for production STEP import)
