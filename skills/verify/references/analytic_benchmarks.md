# Analytic Benchmarks for Rectangular Cavity Verification

## Rectangular Cavity Resonant Frequency

For a rectangular cavity with dimensions `a × b × d` (meters), the resonant frequency
of a TE_mnp or TM_mnp mode is given by:

```
f_mnp = (c / 2) * sqrt( (m/a)^2 + (n/b)^2 + (p/d)^2 )
```

Where:
- `c` = speed of light in vacuum (299,792,458 m/s)
- `m`, `n`, `p` = mode indices (non-negative integers)
- `a` = width (x-dimension)
- `b` = height (y-dimension)
- `d` = depth (z-dimension)

## Mode Naming Convention

Modes are labeled as `TE_mnp` or `TM_mnp`:

- **TE (Transverse Electric)**: Electric field has no component in the propagation direction.
  At least two of `m, n, p` must be non-zero.
- **TM (Transverse Magnetic)**: Magnetic field has no component in the propagation direction.
  All three indices `m, n, p` must be non-zero.

### Mode Index Extraction

Given a mode string like `"TE101"`:
- Type: `TE`
- m = 1, n = 0, p = 1

The regex pattern `^(TE|TM)(\d)(\d)(\d)$` extracts the type and indices.

## Standard Benchmark: TE₁₀₁

The TE₁₀₁ mode of a rectangular cavity is commonly used as a verification benchmark
because it is the dominant (lowest frequency) mode for a typical cavity where `a > b < d`.

For a cavity with `a = 0.03 m`, `b = 0.02 m`, `d = 0.04 m`:

```
f_101 = (299792458 / 2) * sqrt( (1/0.03)^2 + (0/0.02)^2 + (1/0.04)^2 )
      = 149896229 * sqrt( 1111.111... + 0 + 625 )
      = 149896229 * sqrt(1736.111...)
      = 149896229 * 41.666...
      ≈ 6.245 GHz
```

## Acceptance Gate

The verification acceptance gate enforces:

```
relative_error = |f_computed - f_analytic| / f_analytic * 100%
```

**Default tolerance**: 0.1% (configurable via `tol_pct` parameter)

A mode check **passes** when `relative_error < tol_pct`.

The overall gate **passes** when ALL mode checks pass.

## References

1. Pozar, D. M., *Microwave Engineering*, 4th ed., Wiley, 2011.
2. Balanis, C. A., *Advanced Engineering Electromagnetics*, 2nd ed., Wiley, 2012.
3. Jackson, J. D., *Classical Electrodynamics*, 3rd ed., Wiley, 1998. Section 8.7.
