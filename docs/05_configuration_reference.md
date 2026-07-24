# 05 配置说明与接口参考

## 1. 配置原则

配置不是“随便能被程序读到的参数集合”，而是物理问题的一部分。一个可商用配置体系必须做到：

- 每个数值有明确单位；
- 每个字段有类型、范围和默认值；
- 配置有 schema 版本；
- 未知字段默认报错，而不是静默忽略；
- 物理互斥项能够被校验；
- 最终生效配置会完整写入运行清单；
- 默认值的改变属于兼容性事件。

## 2. 当前 C++ Recipe 格式

[当前实现] C++ 编排器只支持一种很小的 YAML 子集：每个顶层项必须写成单行 inline map。

```yaml
recipe:    { name: rectangular_TE101 }
geometry:  { type: box, w: 0.03, h: 0.02, d: 0.04 }
mesh:      { nx: 12, ny: 8, nz: 16 }
solve:     { n_modes: 6 }
verify:    { benchmark: TE101_rectangular, mode: TE101, a: 0.03, b: 0.02, d: 0.04, tol_pct: 0.1 }
```

它不是通用 YAML 解析器，不支持嵌套块、数组、锚点、引号转义或复杂标量。解析器还可能忽略未知字段，因此生产使用前必须替换为成熟 YAML/JSON 库并加 schema 校验。

### 2.1 `recipe`

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `name` | string | 空 | 运行/几何名称；当前未全面清洗文件名 |

建议只使用 ASCII 字母、数字、短横线和下划线：`[A-Za-z0-9_-]+`。

### 2.2 `geometry`

| 字段 | 类型 | 默认 | 单位 | 说明 |
|---|---|---|---|---|
| `type` | string | `box` | — | 当前 C++ 参考编排只支持 `box` |
| `w` | number | 0 | m | x 方向尺寸 |
| `h` | number | 0 | m | y 方向尺寸 |
| `d` | number | 0 | m | z 方向尺寸 |

所有尺寸必须大于零。当前解析器未完整执行严格范围校验，调用方应自行校验。

### 2.3 `mesh`

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `nx` | integer | 2 | x 方向盒网格分段数 |
| `ny` | integer | 2 | y 方向盒网格分段数 |
| `nz` | integer | 2 | z 方向盒网格分段数 |

分段数越大，自由度和稠密求解成本增长越快。当前 C++ CLI 固定调用参考盒网格器，并没有因为系统已安装 Gmsh 就自动走 Gmsh。

### 2.4 `solve`

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `n_modes` | integer | 6 | 请求的正物理模态数量 |

参考 C++ 求解器仅支持 `ndof <= 1500`。官方 `12×8×16` recipe 在当前无 SLEPc 链接的 MSVC CLI 下可能超过该上限并失败。

### 2.5 `verify`

| 字段 | 类型 | 默认 | 单位 | 说明 |
|---|---|---|---|---|
| `benchmark` | string | 空 | — | 基准名称 |
| `mode` | string | `TE101` | — | 解析模式标签 |
| `a` | number | 0 | m | 解析公式 x 尺寸 |
| `b` | number | 0 | m | 解析公式 y 尺寸 |
| `d` | number | 0 | m | 解析公式 z 尺寸 |
| `tol_pct` | number | 0.1 | % | 允许的相对频率误差 |

[限制] 当前验证主要寻找最接近解析频率的计算模态。对简并模式、模式交换或模式缺失，这种匹配可能给出误导结论。生产版应加入场相关性和模式分类。

## 3. CLI 接口

```text
cavity-orch run <recipe.yaml> [--out DIR]
```

示例：

```powershell
.\build-release\cli\cavity-orch.exe run `
  .\recipes\rectangular_TE101.yaml `
  --out .\work\te101-cli
```

退出码：

- `0`：流水线成功；
- `1`：参数错误、未知命令或任一阶段失败。

当前 CLI 只在控制台打印总状态和报告路径。生产版应区分输入错误、依赖错误、数值未收敛和验收失败的退出码。

## 4. Python `CavityDesign` 接口

### 4.1 创建项目

```python
from cavity import CavityDesign

design = CavityDesign(
    project="rect_te101",
    working_dir=r"G:\proj\cavity-runs\rect_te101"
)
```

| 参数 | 默认 | 说明 |
|---|---|---|
| `project` | `cavity` | 项目名和部分产物文件名前缀 |
| `working_dir` | `<cwd>/<project>_cavity` | 运行产物目录 |

建议每次运行使用新的目录，避免旧产物被误认为新结果。

### 4.2 几何

```python
design.modeler.add_box(w=0.03, h=0.02, d=0.04)
design.modeler.add_cylinder(radius=0.01, height=0.04, axis="z")
design.modeler.import_step(r"G:\cad\cavity.step")
```

[限制] `add_box`/`add_cylinder` 当前生成 mock BREP；`import_step` 的 C++ 实现当前返回失败。圆柱若 Gmsh 路径失败会回退成包围盒网格，这只能用于接口演示，不能作为圆柱物理结果。

### 4.3 材料

```python
design.materials.assign_vacuum_cavity()
design.materials.assign_pec_walls()
design.materials.assign(
    region=0,
    epsilon_r=2.2,
    mu_r=1.0,
    sigma=0.0,
    tandelta=0.0009,
    is_pec=False,
)
```

当前离散器对多区域映射能力有限。只有在确认每个四面体的 region id 正确传入装配器后，才能宣称多材料模型有效。

### 4.4 网格

```python
design.mesh(nx=12, ny=8, nz=16, use_gmsh=False)
```

| 参数 | 默认 | 说明 |
|---|---|---|
| `nx, ny, nz` | 2 | 参考盒网格分段 |
| `use_gmsh` | `True` | 若发现 Gmsh 则尝试外部网格，失败会回退盒网格 |

为了可验证的矩形腔示例，建议显式写 `use_gmsh=False`。对真实 CAD，生产版应在 Gmsh 失败时直接报错，不应静默回退包围盒。

### 4.5 求解设置与执行

```python
design.setup(n_modes=6, c=299792458.0)
solution = design.analyze()
```

`analyze()` 执行离散、求解和后处理。结果：

```python
for mode in solution.modes:
    print(mode.index, mode.label, mode.f, mode.Q_total)

print(solution.vtk_path)
print(solution.summary_path)
```

### 4.6 验证

```python
report = design.verify(
    mode="TE101",
    a=0.03,
    b=0.02,
    d=0.04,
    tol_pct=0.1,
)
print(report.gate_pass)
for check in report.checks:
    print(check.f_computed, check.f_analytic, check.error_pct, check.pass_)
```

### 4.7 可视化

```python
html = design.visualize(
    mode="TE101",
    backend="plotly",
    operation="preview",
)
```

后端：

- `plotly`：HTML 预览；
- `pyvista`：切片、等值面、体绘制等；
- `trame`：Web 交互服务。

[限制] 当前 PyVista/Trame 测试存在 API 兼容性收集错误，应锁定经过验证的依赖组合后再作为交付功能。

## 5. 环境变量

| 变量 | 当前用途 | 示例 |
|---|---|---|
| `GMSH_EXE` | 项目约定的 Gmsh 绝对路径 | `G:\program\...\gmsh.exe` |
| `VCPKG_ROOT` | vcpkg 根目录 | `G:\program\cavity-deps\vcpkg` |
| `CAVITY_MSYS2_ROOT` | solver worker 的 MSYS2 根目录 | `G:\program\msys64` |
| `CAVITY_PETSC_VARIANT` | 当前 MSYS2 包变体 | `dso` |
| `PYTHONPATH` | 开发期加载 Python 源和 `.pyd` | `build/python;core/python` |
| `PETSC_DIR` | PETSc 构建/运行环境 | 不应暴露给 MSVC 主构建 |
| `SLEPC_DIR` | SLEPc 构建/运行环境 | 不应暴露给 MSVC 主构建 |

注意：当前 Python facade 的 Gmsh 查找使用 `PATH`，没有直接读取 `GMSH_EXE`。`activate_env.ps1` 会把 Gmsh 目录加入 `PATH`，因此能够兼容。

## 6. 输出目录与文件

典型运行目录：

```text
work/<run_id>/
├─ <project>.brep
├─ mesh.msh
├─ material.json
├─ matrices.npz
├─ modes.json
├─ post_summary.json
├─ field.vtk
├─ verify_report.json
├─ orchestrator_report.txt
└─ status_*.json
```

并非所有入口都会生成全部文件。生产接口应声明每一阶段的必需产物，不应让下游通过“猜某个文件在不在”判断状态。

## 7. 目标生产配置示例

下面是设计目标，不是当前 C++ parser 可直接读取的格式：

```yaml
schema_version: "1.0"
run:
  id: rect-te101-convergence-medium
  work_dir: G:/cavity-runs
  overwrite: false
geometry:
  source: primitive
  unit: m
  primitive:
    type: box
    size: [0.03, 0.02, 0.04]
mesh:
  backend: gmsh-cli
  algorithm_3d: hxt
  order: 1
  characteristic_length:
    max: 0.002
  quality_gate:
    min_scaled_jacobian: 0.05
materials:
  regions:
    cavity:
      epsilon_r: 1.0
      mu_r: 1.0
      loss_tangent: 0.0
  boundaries:
    walls:
      type: PEC
solver:
  backend: slepc-worker
  n_modes: 8
  target:
    frequency_hz: 6.2e9
  tolerance: 1.0e-9
  max_iterations: 500
  report_residuals: true
post:
  normalize: unit_energy
  export: [modes-json, vtk]
verify:
  benchmarks:
    - type: rectangular-cavity
      mode: TE101
      tolerance_percent: 0.1
  require_mesh_convergence: true
```

## 8. 配置优先级建议

目标系统建议采用：

```text
代码安全默认值 < 安装级配置 < 项目配置 < 本次运行参数
```

环境变量只应用于路径、密钥引用或部署差异，不应用于核心物理参数。否则同一 recipe 在两台机器上可能得到不同问题定义，却没有留下记录。
