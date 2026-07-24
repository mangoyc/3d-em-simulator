# 07 测试、数值验证与故障排查

## 1. 测试与验证不是一回事

- **软件测试**：代码是否按设计执行，例如解析器能否读文件、矩阵是否对称。
- **数值验证（verification）**：离散和求解是否正确逼近数学模型。
- **物理确认（validation）**：数学模型是否足以描述真实器件。

一个程序可以“所有单元测试通过”但物理模型错误；也可以与一个实验点碰巧吻合，却包含方向符号或单位错误。三类证据缺一不可。

## 2. 当前仓库体检基线

截至 2026-07-22：

### 2.1 构建

- [已验证] 使用 MSVC、Ninja 和 vcpkg 的全新 Release 构建成功；
- [已验证] 共构建 61 个目标；
- [限制] 仓库尚缺正式 `CMakePresets.json` 和 vcpkg manifest，构建参数不够标准化。

### 2.2 C++ 测试

- [已验证] 10 个测试可执行程序；
- [已验证] 合计 39 个 GoogleTest 测试通过；
- [限制] 在构建根目录运行 `ctest` 显示 0 个测试。

原因是 `enable_testing()` 分散在子目录，顶层缺少统一注册。CI 若只看根目录 `ctest` 可能出现“没有真正运行测试却显示成功”的假绿。

### 2.3 Python 测试

排除两个收集错误文件后的结果：

```text
506 passed
32 failed
2 skipped
```

另有两个测试收集错误：

- PyVista backend 缃少/变更 `_init_offscreen` 接口；
- Trame app 缃少/变更 `_get_active_field_name` 接口。

32 个失败中：

- 9 个是 Hypothesis 对 function-scoped fixture 的 health check；
- 23 个是接口或行为契约不匹配。

结论：Python 生态的主体测试量不小，但当前不能作为发布通过状态。应修复或明确隔离可选可视化后端，并锁定依赖版本。

### 2.4 端到端结果

- [已验证] Gmsh 4.15.2 能独立生成真实四面体网格；
- [已验证] SLEPc 独立本征值烟雾测试通过；
- [限制] 官方 `rectangular_TE101.yaml` 在当前 MSVC C++ CLI 的 solve 阶段受 `ndof <= 1500` 限制；
- [限制] “Gmsh 可用”和“SLEPc 可用”尚未组合成真实 CAD → 网格 → 大规模求解端到端链路。

## 3. 建议测试金字塔

### 3.1 L0：静态检查

- 编译警告视为错误（先逐步清债）；
- 格式化与 lint；
- schema 校验；
- 许可证/SBOM 扫描；
- 密钥和危险命令扫描；
- 依赖漏洞扫描。

### 3.2 L1：单元测试

每个模块针对纯函数和边界值：

- 几何：负尺寸、退化体、包围盒；
- 网格：节点索引、单元方向、退化四面体、边界面；
- 材料：非法 \(\varepsilon_r\)、\(\mu_r\)、\(\sigma\)、区域缺失；
- 离散：局部矩阵解析值、对称性、方向置换不变性；
- 求解：已知小矩阵本征值、重复本征值、零空间、未收敛；
- 后处理：归一化、场重构、能量和单位；
- 验证：解析公式、容差边界、模式匹配。

### 3.3 L2：契约测试

- C++ 写出的 JSON 能被 Python 读取；
- schema 版本不兼容时明确失败；
- MSH 2.2/4.x 的支持范围明确；
- solver worker 请求与结果可往返；
- 路径包含空格和中文时行为一致；
- 每个产物的单位、维度和哈希存在。

### 3.4 L3：集成测试

- OCCT box → 原生 BREP；
- STEP → OCCT 修复 → Gmsh mesh；
- mesh → discretize 的区域与边界标签；
- A/B → 参考、Scipy、SLEPc 三后端对比；
- modes → post 的方向映射一致性；
- post → verify 的模式匹配。

### 3.5 L4：数值基准

- 矩形腔 TE101/TE011/TE110；
- 立方腔简并模式；
- 圆柱腔 Bessel 根基准；
- 均匀介质频率缩放；
- 网格加密收敛率；
- 不同后端结果一致性；
- Q 因子与文献或可信工具对比。

### 3.6 L5：系统与交付测试

- 干净 Windows VM 安装/卸载；
- 无管理员权限运行；
- 离线部署；
- 路径空间和 Unicode；
- 长时间参数扫描；
- 内存不足、磁盘不足、worker 被杀死；
- 并发运行目录隔离；
- 崩溃后的诊断包和恢复。

## 4. 构建与 C++ 测试命令

```powershell
.\scripts\activate_env.ps1

cmake -S . -B build-release -G Ninja `
  -DCMAKE_BUILD_TYPE=Release `
  -DCMAKE_TOOLCHAIN_FILE="$env:VCPKG_ROOT\scripts\buildsystems\vcpkg.cmake" `
  -DCAVITY_BUILD_TESTS=ON

cmake --build build-release --parallel
```

顶层 CTest 修复前，可以直接运行已构建测试程序：

```powershell
Get-ChildItem .\build-release -Recurse -Filter '*tests.exe' |
  ForEach-Object { & $_.FullName }
```

生产修复后标准命令应为：

```powershell
ctest --test-dir build-release --output-on-failure
```

并校验测试数不为 0。

## 5. Python 测试策略

建议把可选后端拆成 markers：

```text
core          必跑：numpy/scipy + C++ bindings
gmsh          依赖外部 Gmsh
visual-plotly 可选轻量可视化
visual-vtk    PyVista/VTK
visual-trame  Trame Web
slow          收敛与性能测试
```

CI 层级：

- 每次提交：core + 快速基准；
- 每日：Gmsh、PyVista、Trame、SLEPc worker；
- 发布候选：完整矩阵、干净 VM、离线安装、性能基线。

Hypothesis fixture 失败不应简单全局 suppress。优先判断 fixture 是否真的应该 function scoped；如果状态共享是有意行为，仅在具体测试上使用有注释的 suppression。

## 6. 数值验收门禁

每个模式至少记录：

- \(\lambda\)、\(f\)、\(\omega\)；
- 求解器 converged reason；
- 迭代次数；
- 相对残差；
- B-范数；
- 电/磁能；
- 散度或伪模指标；
- 与目标模式的 MAC；
- 网格 id 和 free DOF。

建议初始门禁：

| 指标 | 教学/回归建议 | 商用建议 |
|---|---:|---:|
| 特征对相对残差 | `< 1e-7` | 按风险设为 `1e-9` 或更严 |
| TE101 解析频率误差 | `< 0.1%` | 结合网格外推和用途 |
| 相邻网格频率变化 | `< 0.1%` | 由设计容差预算确定 |
| 矩阵对称性误差 | 接近机器精度 | 阻断发布 |
| NaN/Inf | 0 | 0 |

这些阈值不是普适真理。最终门禁应由器件性能容差反推，而不是因为某次运行容易通过就选一个数。

## 7. 矩阵与装配诊断

### 7.1 检查矩阵尺寸

```text
A.shape == B.shape == (ndof, ndof)
len(edge_to_dof) 与网格全局边数一致
free DOF + constrained DOF == 全部可识别 DOF
```

### 7.2 检查对称性

\[
e_A=\frac{\|A-A^T\|}{\|A\|},
\qquad
e_B=\frac{\|B-B^T\|}{\|B\|}.
\]

明显不对称常来自：

- COO 重复项合并错误；
- 局部到全局边方向符号不一致；
- 只写了矩阵一个三角区；
- 材料张量转置或索引错误。

### 7.3 检查单元质量

退化或近退化四面体会导致雅可比接近零、基函数梯度巨大、矩阵病态。装配前应拒绝负体积/零体积单元，并报告最差单元 id 和质量。

## 8. 常见故障排查表

| 现象 | 可能原因 | 检查与处理 |
|---|---|---|
| 找不到 `gmsh` | PATH 未激活 | 运行 `activate_env.ps1`，检查 `$env:GMSH_EXE` |
| Gmsh 读 BREP 失败 | 当前是 mock BREP | 矩形示例用参考盒网格；完成 OCCT 原生导出 |
| `STEP import failed` | OCCT 导入未实现 | 不是路径问题；需要实现 `STEPControl_Reader` 路径 |
| CLI 报 `ndof <= 1500` | 参考稠密求解器超限 | 用粗网格烟雾测试、Python Scipy 或接入 SLEPc worker |
| 出现大量近零模 | curl-curl 梯度零空间 | 配置 nullspace/shift，并过滤、检查散度 |
| 频率差 1000 倍 | mm/m 单位混淆 | 所有输入换成 SI，并记录 geometry unit |
| 场在单元间翻转 | 边方向未一致传播 | 对照装配与后处理的 orientation map |
| 频率合理但 Q 异常 | 场归一化、curl(E)/H、表面积分错误 | 做单位储能归一化和解析/文献 Q 基准 |
| `ctest` 0 tests | 顶层未启用测试 | 顶层 `enable_testing()`，CI 断言测试数 |
| PyVista/Trame import error | 依赖 API 漂移 | 锁定兼容版本或修适配层，分离可选测试 |
| Python 演示报 GBK `UnicodeEncodeError` | 控制台无法输出 `✓/✗` | 运行前设置 ``$env:PYTHONUTF8='1'``，源码后续改用可降级符号 |
| MSVC 链接 PETSc 失败 | 混用 MinGW 库 | 停止直链，使用独立 worker |
| 中文路径写文件失败 | 第三方或窄字符 API | 用 ASCII run dir 临时规避，并补 Unicode 契约测试 |
| 结果每次略有不同 | 并行/排序/初始向量差异 | 固定版本和种子，按频率+MAC 对比而非向量逐项 |

## 9. 性能测试

至少跟踪：

- 几何处理耗时；
- 网格耗时、节点/单元数；
- 装配耗时、A/B 非零元数；
- 求解耗时、迭代数、线性求解次数；
- 峰值内存；
- 结果文件大小；
- 每自由度装配和求解成本。

性能回归不能只看总时间，因为网格数量变化会掩盖算法退化。应同时归一化到 DOF 或 nnz，并在同类硬件、固定线程数上比较。

## 10. 发布前检查清单

- [ ] 干净构建成功，无未解释警告；
- [ ] CTest 实际运行且测试数符合预期；
- [ ] Python 必跑测试 100% 通过；
- [ ] TE101、简并腔、均匀介质基准通过；
- [ ] 三档网格收敛通过；
- [ ] 参考/Scipy/SLEPc 结果在容差内一致；
- [ ] 依赖环境验证全部通过；
- [ ] 安装、升级、卸载、离线流程通过；
- [ ] SBOM、NOTICE、许可证包完整；
- [ ] 漏洞、安全和命令注入检查通过；
- [ ] 版本、提交、配置和产物哈希可追溯；
- [ ] 已知限制写入发行说明。

## 11. 失败诊断包

商用版出现失败时应允许一键导出诊断包，至少包含：

```text
run_manifest.json
effective_config.yaml
stage_status.json
tool_versions.txt
sanitized.log
mesh_meta.json
matrix_meta.json
solver_report.json
verify_report.json
```

CAD、场数据或客户路径可能敏感，默认不应无提示打包；诊断包必须支持脱敏和用户确认。
