---
name: "verify"
description: "Analytic benchmark verification with acceptance gate for cavity eigenmode accuracy"
version: "0.1.0"
allowed-tools:
  - Read
  - Write
metadata:
  author: "cavity-team"
  license: "BSD-3-Clause"
---

# Verify Skill

Analytic benchmark verification — compares computed cavity eigenmode frequencies against
closed-form analytic solutions and enforces an acceptance gate (default: relative error < 0.1%).

## Capabilities

- **Rectangular cavity analytic benchmark**: Computes the analytic resonant frequency for
  TE/TM modes using `f = (c/2) * sqrt((m/a)^2 + (n/b)^2 + (p/d)^2)` and compares against
  computed results from the post skill.
- **Acceptance gate**: Enforces that the relative error between computed and analytic
  frequencies is below a configurable tolerance (default 0.1%).
- **Per-mode check report**: Produces a detailed report with per-mode pass/fail status.

## Input Parameters

The skill accepts a JSON input file with the following fields:

| Parameter           | Type   | Required | Description                                      |
|---------------------|--------|----------|--------------------------------------------------|
| `post_summary_path` | string | yes      | Path to `post_summary.json` from the post skill  |
| `benchmark`         | object | yes      | Benchmark specification (see below)              |
| `tol_pct`           | number | no       | Acceptance tolerance in percent (default: 0.1)   |

### Benchmark Object

| Field  | Type   | Required | Description                                 |
|--------|--------|----------|---------------------------------------------|
| `name` | string | yes      | Benchmark name, e.g. "TE101_rectangular"    |
| `mode` | string | yes      | Mode label matching `^(TE|TM)\d{3}$`        |
| `a`    | number | yes      | Cavity dimension a in meters (> 0)          |
| `b`    | number | yes      | Cavity dimension b in meters (> 0)          |
| `d`    | number | yes      | Cavity dimension d in meters (> 0)          |
| `c`    | number | no       | Speed of light (default: 299792458.0 m/s)   |

### Example Input

```json
{
  "post_summary_path": "work/run_001/post_summary.json",
  "benchmark": {
    "name": "TE101_rectangular",
    "mode": "TE101",
    "a": 0.03,
    "b": 0.02,
    "d": 0.04
  },
  "tol_pct": 0.1
}
```

## Output Artifacts

| File                  | Format | Description                                    |
|-----------------------|--------|------------------------------------------------|
| `verify_report.json`  | JSON   | Detailed verification report with per-mode checks |
| `verify_status.json`  | JSON   | Execution status                               |

### verify_report.json Structure

```json
{
  "gate_pass": true,
  "benchmark": "TE101_rectangular",
  "tol_pct": 0.1,
  "checks": [
    {
      "mode": "TE101",
      "f_computed": 6.258e9,
      "f_analytic": 6.258e9,
      "error_pct": 0.002,
      "pass": true
    }
  ]
}
```

## How to Run

```bash
python scripts/run_verify.py <input.json> <run_dir>
```

Where:
- `<input.json>` — path to the JSON input file conforming to the verify input contract
- `<run_dir>` — directory where output artifacts will be written

## Dependencies

- `cavity.verify` pybind11 module (C++ verification core)
- Post skill output (`post_summary.json`)
