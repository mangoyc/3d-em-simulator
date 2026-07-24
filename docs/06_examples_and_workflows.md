# 06 示例与工作流

## 1. 示例分级

本章示例分为三类：

- **解析教学示例**：无需 C++ 内核，帮助理解公式和产物流程；
- **参考数值示例**：使用内置网格和当前 C++/Python 核心；
- **生产路径烟雾示例**：验证 Gmsh 和 SLEPc 独立依赖可运行，不表示二者已接入端到端主流程。

## 2. 示例 A：手算矩形腔 TE101

参数：

```text
a = 0.03 m
b = 0.02 m
d = 0.04 m
c = 299792458 m/s
mode = TE101
```

公式：

\[
f=\frac{c}{2}\sqrt{(1/a)^2+(0/b)^2+(1/d)^2}.
\]

计算：

```text
1/a = 33.333333 1/m
1/d = 25.000000 1/m
sqrt((1/a)^2 + (1/d)^2) = 41.666667 1/m
f = 6.245676208 GHz
```

Python 验算：

```python
from math import sqrt

c = 299_792_458.0
a, b, d = 0.03, 0.02, 0.04
f = c / 2 * sqrt((1 / a) ** 2 + (0 / b) ** 2 + (1 / d) ** 2)
print(f"{f / 1e9:.9f} GHz")
```

预期：

```text
6.245676208 GHz
```

这个结果是连续理想 PEC 真空腔的解析值，不含有限电导、加工圆角、螺钉、缝隙和材料误差。

## 3. 示例 B：纯 Python 流程演示

仓库根目录已有：

```powershell
$env:PYTHONUTF8 = '1'
python .\demo_te101.py
```

它会在 `work/demo_box_te101` 生成一组阶段产物，并展示。显式设置
`PYTHONUTF8=1` 是为了避免中文 Windows 的 GBK 控制台无法输出 `✓/✗`
字符；这不改变计算内容。

```text
geo → mesh → material → discretize → solve → post → verify
```

重要说明：该演示的求解阶段使用解析解，矩阵和部分场数据也是教学占位。它适合理解流程、状态文件和报告结构，不能作为有限元精度证明。

## 4. 示例 C：Python `CavityDesign` 参考数值路径

### 4.1 构建前提

先构建 pybind11 扩展，并让 Python 同时找到：

- `build/python` 中的 `.pyd`；
- `core/python` 中的纯 Python facade。

开发会话示例：

```powershell
$env:PYTHONPATH = "$(Resolve-Path .\build-release\python);$(Resolve-Path .\core\python);$(Resolve-Path .)"
```

实际构建输出目录可能不同，请以 `.pyd` 所在目录为准。

### 4.2 运行仓库示例

```powershell
python .\examples\cavity_design_quickstart.py
```

核心代码等价于：

```python
import tempfile
from cavity import CavityDesign

a, b, d = 0.03, 0.02, 0.04
workdir = tempfile.mkdtemp(prefix="cavity_")

design = CavityDesign("rect_te101", working_dir=workdir)
design.modeler.add_box(w=a, h=b, d=d)
design.materials.assign_vacuum_cavity()
design.materials.assign_pec_walls()
design.mesh(nx=12, ny=8, nz=16, use_gmsh=False)
design.setup(n_modes=6)
solution = design.analyze()

for mode in solution.modes:
    print(mode.index, mode.label, mode.f / 1e9, mode.Q_total)

report = design.verify(
    mode="TE101",
    a=a,
    b=b,
    d=d,
    tol_pct=0.1,
)
print("gate_pass =", report.gate_pass)
```

为什么显式 `use_gmsh=False`：当前几何文件是 mock BREP。矩形盒参考网格器才是这条示例的可信几何/网格路径。

## 5. 示例 D：C++ CLI

### 5.1 最小命令

```powershell
.\build-release\cli\cavity-orch.exe run `
  .\recipes\rectangular_TE101.yaml `
  --out .\work\te101-cli
```

### 5.2 当前已知限制

官方 recipe 使用 `12×8×16` 网格，当前 MSVC CLI 若未链接 SLEPc，会调用 `ndof <= 1500` 的参考稠密求解器，因此可能在 solve 阶段失败。

这不是“环境没装好”，而是生产求解后端尚未集成。不要为了让命令变绿而隐藏失败；可采用：

- 用更粗网格做 CLI 流程烟雾测试；
- 用 Python facade 的 Scipy 后端做中等规模验证；
- 完成 SLEPc worker 后再把细网格 recipe 设为 CLI 发布门禁。

一个仅用于流程烟雾测试的 recipe：

```yaml
recipe:   { name: rectangular_TE101_smoke }
geometry: { type: box, w: 0.03, h: 0.02, d: 0.04 }
mesh:     { nx: 3, ny: 2, nz: 4 }
solve:    { n_modes: 3 }
verify:   { benchmark: TE101_rectangular, mode: TE101, a: 0.03, b: 0.02, d: 0.04, tol_pct: 20.0 }
```

20% 容差只适合烟雾测试，不是精度验收。

## 6. 示例 E：Gmsh 独立烟雾测试

先激活环境：

```powershell
.\scripts\activate_env.ps1
```

执行：

```powershell
& $env:GMSH_EXE `
  .\scripts\smoke\gmsh_box.geo `
  -3 -format msh2 `
  -o .\work\env-smoke\gmsh_box.msh
```

检查输出：

```powershell
Get-Item .\work\env-smoke\gmsh_box.msh
```

这验证 Gmsh 可执行文件、动态库和 3D 网格功能正常。它不验证 OCCT mock BREP 链路。

## 7. 示例 F：SLEPc 独立烟雾测试

最简单方式是运行完整环境检查：

```powershell
.\scripts\verify_environment.ps1
```

脚本会在 MSYS2/MinGW64 中编译并执行 `scripts/smoke/slepc_smoke.c`。预期输出包含：

```text
SLEPc smoke: lambda=2 relative_error=<很小的数>
```

这证明 PETSc/SLEPc 的编译、链接和运行时可用，但不证明项目矩阵已经能由 SLEPc worker 消费。

## 8. 示例 G：网格收敛实验

建议对同一个矩形腔运行三档网格：

```text
粗：4 × 3 × 5
中：8 × 6 × 10
细：12 × 8 × 16
```

记录表：

| 网格 | 四面体数 | free DOF | TE101/GHz | 残差 | 相邻变化/% | 耗时/s |
|---|---:|---:|---:|---:|---:|---:|
| 粗 |  |  |  |  | — |  |
| 中 |  |  |  |  |  |  |
| 细 |  |  |  |  |  |  |

判定建议：

- 每档求解都收敛；
- 目标模式用 MAC/场型而非索引追踪；
- 相邻频率变化低于项目容差；
- 最细网格与解析解误差满足验收；
- 没有通过“忽略某些失败模式”人为得到结果。

## 9. 示例 H：均匀介质频率缩放

若矩形腔均匀填充 \(\varepsilon_r=4\)、\(\mu_r=1\)，理想频率约为真空的：

\[
\frac{1}{\sqrt{4\times1}}=\frac{1}{2}.
\]

TE101 预期约：

```text
6.245676208 / 2 = 3.122838104 GHz
```

这是材料装配的好基准。但在当前项目中，必须先确认 `region_of_tet` 与材料 ID 真正传入每个单元，才可把它作为自动验收。

## 10. 示例 I：参数扫描的正确思路

假设扫描宽度 \(a\)：

```python
widths = [0.028, 0.029, 0.030, 0.031, 0.032]
results = []

for a in widths:
    # 每个参数使用独立 run_dir
    # 建模、网格、求解
    # 用上一点场型和 MAC 追踪同一模式
    # 保存 a、f、残差、网格统计和版本
    pass
```

工程要点：

- 不复用含旧文件的运行目录；
- 几何变化后网格缓存必须失效；
- 不假设第 0 个模态始终是 TE101；
- 记录每点的收敛状态；
- 扫描结束后检查频率曲线是否连续；
- 失败点不能用 0 或 NaN 静默替代。

## 11. 如何阅读一次失败

按阶段定位：

```text
geo 失败         → CAD、单位、拓扑或路径
mesh 失败        → 几何有效性、Gmsh、网格尺度/质量
material 失败    → 材料参数或区域标签
discretize 失败  → 单元退化、方向、边界 DOF、矩阵装配
solve 失败       → 规模上限、零空间、shift、线性求解器
post 失败        → 模态向量/DOF 映射、场重构、文件权限
verify 失败      → 网格误差、模式匹配、单位或真实算法问题
```

不要一看到 verify 失败就放宽容差。先判断是解析尺寸、单位、模式匹配、网格收敛还是求解器错误。
