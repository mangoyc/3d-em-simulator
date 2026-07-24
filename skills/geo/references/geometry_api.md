# Geometry API Reference

C++ geometry core exposed via pybind11 as `cavity.geo`.

## Module: `cavity.geo`

### GeometryBuilder

Static class providing geometry construction methods.

#### `GeometryBuilder.build(spec, out_dir, name)`

Builds a parametric geometry (box or cylinder) and writes the B-rep file to disk.

**Parameters:**

| Name      | Type           | Description                                    |
|-----------|----------------|------------------------------------------------|
| `spec`    | `GeometrySpec` | Specification describing the geometry to build |
| `out_dir` | `str`          | Output directory for the .brep file            |
| `name`    | `str`          | Base name for the output file                  |

**Returns:** `GeometryResult`

**Raises:**
- `ValueError` — if spec contains invalid parameters (dimensions ≤ 0)
- `RuntimeError` — if B-rep construction or file write fails

#### `GeometryBuilder.import_step(step_path, out_dir, name)`

Imports a STEP/IGES file and produces a B-rep with bounding box.

**Parameters:**

| Name        | Type  | Description                         |
|-------------|-------|-------------------------------------|
| `step_path` | `str` | Path to the .step or .iges file     |
| `out_dir`   | `str` | Output directory for the .brep file |
| `name`      | `str` | Base name for the output file       |

**Returns:** `GeometryResult`

**Raises:**
- `ValueError` — if step_path is empty or file does not exist
- `RuntimeError` — if STEP reading or translation fails

---

## Types

### GeometrySpec

Input specification for geometry construction.

```python
class GeometrySpec:
    kind: GeometrySpec.Kind  # Box, Cylinder, or Step
    box: BoxSpec             # populated when kind == Box
    cylinder: CylinderSpec   # populated when kind == Cylinder
    step: StepSpec           # populated when kind == Step
```

#### GeometrySpec.Kind (Enum)

| Value      | Description                              |
|------------|------------------------------------------|
| `Box`      | Parametric rectangular box               |
| `Cylinder` | Parametric cylinder (axis along Z)       |
| `Step`     | Import from external STEP/IGES file      |

### BoxSpec

```python
class BoxSpec:
    w: float  # width in meters (> 0)
    h: float  # height in meters (> 0)
    d: float  # depth in meters (> 0)
```

### CylinderSpec

```python
class CylinderSpec:
    r: float  # radius in meters (> 0)
    h: float  # height in meters (> 0), axis along Z
```

### StepSpec

```python
class StepSpec:
    path: str  # file system path to .step/.iges file
```

### GeometryResult

Output from geometry construction.

```python
class GeometryResult:
    ok: bool             # True if construction succeeded
    brep_path: str       # path to written .brep file
    error: str           # error message when ok == False
    bbox: BoundingBox    # axis-aligned bounding box of the body
    vertex_count: int    # number of vertices (sanity check)
    face_count: int      # number of faces

    def empty(self) -> bool:
        """Returns True if not ok or bounding box is degenerate."""
```

### BoundingBox

Axis-aligned bounding box.

```python
class BoundingBox:
    min: Vec3  # minimum corner
    max: Vec3  # maximum corner

    def width(self) -> float:   # max.x - min.x
    def height(self) -> float:  # max.y - min.y
    def depth(self) -> float:   # max.z - min.z
    def degenerate(self) -> bool:  # True if any dimension <= 0
```

### Vec3

3D point in meters.

```python
class Vec3:
    x: float  # default 0.0
    y: float  # default 0.0
    z: float  # default 0.0
```

---

## Usage Example

```python
import cavity.geo

# Build a parametric box
spec = cavity.geo.GeometrySpec()
spec.kind = cavity.geo.GeometrySpec.Kind.Box
spec.box = cavity.geo.BoxSpec()
spec.box.w = 0.03  # 3 cm
spec.box.h = 0.02  # 2 cm
spec.box.d = 0.04  # 4 cm

result = cavity.geo.GeometryBuilder.build(spec, "/tmp/run_001", "geometry")

if result.ok:
    print(f"B-rep written to: {result.brep_path}")
    print(f"Bounding box: {result.bbox.width()} x {result.bbox.height()} x {result.bbox.depth()}")
    print(f"Vertices: {result.vertex_count}, Faces: {result.face_count}")
else:
    print(f"Error: {result.error}")
```
