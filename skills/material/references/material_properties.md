# Material Properties API Reference

C++ material core exposed via pybind11 as `cavity.material`.

## Module: `cavity.material`

### MaterialBuilder

Static class providing material library construction methods.

#### `MaterialBuilder.make_default_library()`

Creates a default material library with vacuum cavity interior and PEC walls.

**Parameters:** None

**Returns:** `MaterialLibResult`

**Default values:**
- Cavity: epsilon_r=1.0, mu_r=1.0, sigma=0.0, tandelta=0.0, is_pec=False
- Wall: epsilon_r=1.0, mu_r=1.0, sigma=5.8e7, tandelta=0.0, is_pec=True

#### `MaterialBuilder.from_region_map(regions)`

Builds a material library from an explicit region-to-material map.

**Parameters:**

| Name      | Type                           | Description                          |
|-----------|--------------------------------|--------------------------------------|
| `regions` | `list[tuple[int, Material]]`   | Region ID to Material mapping        |

**Returns:** `MaterialLibResult`

**Notes:** Region 0 defaults to vacuum (cavity) if not provided in the map.

#### `MaterialBuilder.query(lib, region_id)`

Queries material for a specific region ID, falling back to cavity default.

**Parameters:**

| Name        | Type              | Description                        |
|-------------|-------------------|------------------------------------|
| `lib`       | `MaterialLibrary` | The material library to query      |
| `region_id` | `int`             | Region identifier to look up       |

**Returns:** `Material`

---

## Types

### Material

Electromagnetic material parameters for a single region.

```python
class Material:
    epsilon_r: float   # relative permittivity (default: 1.0)
    mu_r: float        # relative permeability (default: 1.0)
    sigma: float       # conductivity in S/m (default: 0.0; PEC wall → very large)
    tandelta: float    # dielectric loss tangent (default: 0.0)
    is_pec: bool       # True if perfect electric conductor (default: False)
```

#### Field Descriptions

| Field       | Unit  | Range       | Description                                      |
|-------------|-------|-------------|--------------------------------------------------|
| `epsilon_r` | —     | > 0         | Relative permittivity (1.0 = vacuum)             |
| `mu_r`      | —     | > 0         | Relative permeability (1.0 = non-magnetic)       |
| `sigma`     | S/m   | ≥ 0         | Electrical conductivity (0 = lossless dielectric)|
| `tandelta`  | —     | ≥ 0         | Loss tangent (0 = lossless)                      |
| `is_pec`    | —     | bool        | Perfect electric conductor flag                  |

### MaterialLibrary

Collection of materials indexed by region ID.

```python
class MaterialLibrary:
    by_id: list[Material]       # index = region ID (0 reserved for cavity)
    cavity_default: Material    # vacuum (region 0 default)
    wall_default: Material      # PEC wall default
```

### MaterialLibResult

Result type returned by builder functions.

```python
class MaterialLibResult:
    ok: bool              # True if construction succeeded
    lib: MaterialLibrary  # the constructed library
    error: str            # error message when ok == False
```

---

## Usage Example

```python
import cavity.material

# Build default library (vacuum cavity, PEC walls)
result = cavity.material.MaterialBuilder.make_default_library()

if result.ok:
    lib = result.lib
    print(f"Cavity: eps_r={lib.cavity_default.epsilon_r}, mu_r={lib.cavity_default.mu_r}")
    print(f"Wall: sigma={lib.wall_default.sigma}, is_pec={lib.wall_default.is_pec}")
    print(f"Regions defined: {len(lib.by_id)}")
else:
    print(f"Error: {result.error}")
```

---

## Physical Context

### Cavity Interior (vacuum)
- ε_r = 1.0, μ_r = 1.0, σ = 0 S/m
- Electromagnetic waves propagate at speed of light c = 299,792,458 m/s

### PEC Wall (copper-like)
- σ ≈ 5.8 × 10⁷ S/m (copper conductivity)
- is_pec = True: idealized perfect electric conductor boundary condition
- In practice, finite conductivity determines Q factor via skin depth

### Dielectric Filling
- ε_r > 1: reduces resonant frequency by factor 1/√ε_r
- tan δ > 0: introduces dielectric loss, reduces Q factor
