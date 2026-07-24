# 08 商用化、依赖合规与工程路线图

## 1. 当前结论

当前项目适合继续做技术验证和架构演进，但还不应直接以“工业级通用腔体求解器”对外交付。主要原因不是代码数量，而是几条关键生产链路尚未闭环：

- 真实 OCCT CAD/BREP/STEP；
- Gmsh 与真实几何的可靠网格链路；
- SLEPc 大规模求解 worker；
- 多区域材料与边界标签；
- 后处理方向和 Q 的数值验证；
- 统一编排和版本化契约；
- 100% 通过的发布测试；
- 许可证、SBOM、安全和安装包。

## 2. 开源依赖是否需要手动处理

需要，但“手动处理”不应理解为每台机器临时下载几个压缩包。商用项目应把依赖处理自动化并纳入供应链治理：

1. 固定版本或提交；
2. 从官方或企业镜像获取；
3. 校验 SHA-256/签名；
4. 记录许可证与源码获取方式；
5. 生成 SBOM；
6. 在干净环境自动安装和验证；
7. 升级经过安全、兼容和数值回归；
8. 发布包携带必要 NOTICE/许可证材料。

目前根目录 `dependencies.lock.json` 已记录本次 Windows 基线，但还需要补：

- vcpkg manifest；
- Python lock；
- MSYS2 包快照/内部镜像策略；
- 自动生成的 SPDX 或 CycloneDX SBOM；
- 依赖来源和许可证审查记录。

## 3. 关键许可证边界

> 以下是工程建议，不构成法律意见；正式商用前应由企业法务按实际分发方式审查。

### 3.1 OpenCASCADE Technology（OCCT）

OCCT 官方文档说明其采用 LGPL 2.1，并带有 OCCT exception。通常可以在专有软件中动态链接使用，但仍需履行许可证、版权声明、修改披露和允许替换/重新链接等适用义务。

官方入口：[Open CASCADE Technology Documentation](https://dev.opencascade.org/doc/overview/html/index.html)

工程建议：

- 优先动态链接；
- 不修改 OCCT，或对修改建立独立补丁和源码发布流程；
- 安装包附带对应许可证与版权声明；
- 保存准确的源码版本和构建选项；
- 与法务确认 exception 对具体产品分发方式的适用性。

### 3.2 Gmsh

Gmsh 开源版采用 GPL。将其库直接链接或把 GPL 代码合入闭源产品可能带来强 copyleft 义务。Gmsh 也提供商业许可选项。

官方入口：[Gmsh 官网与许可说明](https://gmsh.info/)

当前架构选择独立 CLI/进程边界，有利于模块隔离，但“独立进程就一定没有 GPL 风险”不是自动结论。仍需评估：

- 是否随产品一起分发；
- 是否修改 Gmsh；
- 主产品和 Gmsh 之间的耦合程度；
- 是否向客户提供源代码/许可证文本；
- 是否应采购 Gmsh 商业许可。

若希望最低法律不确定性，可采购商业许可，或允许用户自行安装并配置兼容网格器，同时保持可替换 adapter。

### 3.3 PETSc 与 SLEPc

PETSc 和 SLEPc 采用宽松的 2-clause BSD 风格许可证，通常适合商用，但仍需保留版权与许可证声明。

- [PETSc License](https://petsc.org/release/install/license/)
- [SLEPc User Manual](https://slepc.upv.es/release/documentation/manual/slepc-manual.pdf)

还要审查它们带入的可选线性代数、MPI、BLAS/LAPACK 和直接求解器依赖，因为组合发行物的合规要求由所有实际打包组件共同决定。

### 3.4 Python 与可视化依赖

NumPy、SciPy、pybind11、Plotly、PyVista、VTK、Trame 等需要逐项确认版本和许可证。尤其不要只看顶层包许可证；wheel 可能包含或依赖本地二进制组件。

## 4. 建议的依赖治理清单

每个依赖至少记录：

| 字段 | 示例 |
|---|---|
| 名称与版本 | OpenCASCADE 7.9.1 |
| 来源 | 官方/vcpkg/企业镜像 |
| commit 或包哈希 | SHA-256 / Git commit |
| 许可证 | LGPL-2.1 + exception |
| 链接方式 | 动态/静态/独立进程 |
| 是否修改 | 否；或补丁链接 |
| 是否随产品分发 | 是/否 |
| 源码提供方式 | URL/随附归档/书面请求 |
| NOTICE 要求 | 文件路径 |
| 安全状态 | CVE 扫描日期与例外 |
| 所有者 | 负责升级和响应的团队 |

## 5. 商用目标架构的发布单元

建议拆分为：

```text
cavity-core-runtime
  MSVC 核心 DLL/CLI、Python 扩展、配置 schema

cavity-geometry-runtime
  OCCT DLL、许可证、几何 adapter

cavity-mesher-adapter
  Gmsh 进程 adapter；Gmsh 本体按法律方案单独分发/安装

cavity-solver-worker
  MSYS2/MinGW64 PETSc/SLEPc worker 及独立运行库

cavity-python-sdk
  CavityDesign、报告和自动化接口

cavity-diagnostics
  环境验证、日志、SBOM、诊断包工具
```

组件化的意义是明确版本、升级和许可证边界，不是为了制造更多仓库。

## 6. P0：先形成可信闭环

### 6.1 构建与测试

- 顶层加入 `enable_testing()`；
- 增加 `CMakePresets.json`；
- 增加 vcpkg manifest 和 baseline；
- 锁定 Python 依赖；
- 修复全部核心 Python 测试；
- CI 断言测试数量，杜绝 0 tests 假绿。

### 6.2 几何

- 用 OCCT 实现 box/cylinder 原生 shape；
- 用 `BRepTools::Write` 输出原生 BREP；
- 用 `STEPControl_Reader` 导入 STEP；
- 做 shape healing、有效性和实体数检查；
- 建立稳定的 region/boundary 标签。

### 6.3 网格

- adapter 使用参数数组而不是 shell 拼接；
- 使用 `GMSH_EXE` 或显式配置路径；
- 记录 Gmsh 版本和完整命令参数；
- 解析实体/物理组并保留材料与边界映射；
- 真实 CAD 失败时禁止静默回退包围盒。

### 6.4 数值核心

- 审核 Nédélec 局部矩阵；
- 把全局边方向显式传到后处理；
- 完成多区域材料装配；
- 修正场导出命名，不能把 `curl(E)` 当 `E`；
- 输出矩阵和特征对残差；
- 建立 TE101、简并腔和介质腔基准。

### 6.5 大规模求解

- 定义 solver worker v1 协议；
- 完成 SLEPc 初始化、EPS/ST/KSP/PC 配置；
- 支持目标频率和 shift-invert；
- 处理梯度 nullspace；
- 输出收敛原因、残差和性能统计；
- worker 崩溃/超时可诊断。

## 7. P1：形成可交付产品

- 统一 C++/Python/skills 的权威编排逻辑；
- 严格版本化 recipe schema；
- 运行清单、哈希和可重现缓存；
- MSI/MSIX 或企业安装器；
- 运行库自动发现和 DLL 诊断；
- 一键环境检查和诊断包；
- 日志分级、错误码和用户可读修复建议；
- 参数扫描与 MAC 模式追踪；
- 软件签名和发布制品签名；
- SBOM、NOTICE 和第三方源码归档。

## 8. P2：提高数值与工程能力

- 二阶/高阶棱边元；
- 曲面高阶网格；
- 自适应网格；
- 阻抗边界、介质损耗和复本征值；
- 更可靠 Q 因子；
- 圆柱腔、介质谐振器和公开工业基准；
- MPI 并行和大模型性能优化；
- 任务队列、资源配额和断点恢复；
- 完整结果数据库和对比报告。

## 9. P3：扩展产品范围

在本征模基础稳定后，再考虑：

- 端口激励和 S 参数；
- 波导与开放边界；
- PML；
- 热/结构耦合；
- 公差和不确定性量化；
- 优化算法和代理模型；
- 多用户计算平台。

不要在 P0 闭环前同时铺开这些方向，否则会放大接口漂移和验证债务。

## 10. 商用验收定义

一个可对外交付的最小版本至少应满足：

### 功能

- STEP 导入、盒体和圆柱体可端到端计算；
- PEC 与至少一种均匀介质可信；
- 可求指定频段内的若干模式；
- 导出频率、场、残差、Q/能量和验证报告。

### 数值

- 公开基准覆盖几何、材料、简并、网格收敛；
- 参考/生产后端在容差内一致；
- 每个返回模式都有残差和收敛状态；
- 模式跟踪不会只依赖索引。

### 工程

- 干净机器可自动安装；
- 无需用户手动复制 DLL 或改系统 PATH；
- 核心测试全绿且有 CI；
- 错误可诊断，运行可恢复；
- 性能和资源上限有声明。

### 合规与安全

- 法务审核通过；
- SBOM/NOTICE/许可证齐全；
- 所有外部命令无 shell 注入；
- 制品签名和哈希验证；
- CAD 与运行数据有权限和隐私策略。

## 11. 在另一环境复现本次部署的流程摘要

1. 在数据盘创建 `cavity-deps`、`msys64`、源码和缓存目录。
2. 安装 MSVC/Windows SDK/CMake/Ninja/Git/Python。
3. 按 `dependencies.lock.json` 部署 Gmsh 并校验 SHA-256。
4. 固定 vcpkg commit，安装 OCCT/GTest/pybind11。
5. 固定 MSYS2 快照，安装 GCC/pkgconf/PETSc/SLEPc。
6. 运行 `scripts/activate_env.ps1`，只激活当前会话。
7. 运行 `scripts/verify_environment.ps1`，验证真实网格和真实本征值计算。
8. 用 vcpkg toolchain 完成 MSVC Release 构建。
9. 实际运行 C++/Python 测试并确认测试数量。
10. 运行解析教学示例、参考数值示例和数值基准。
11. 归档版本、哈希、日志、SBOM 和验收报告。

## 12. 下一轮优化的推荐顺序

```text
测试入口修复
  → OCCT 真实几何
  → Gmsh 安全适配与标签
  → 边方向/材料装配审计
  → SLEPc worker
  → 端到端数值基准
  → 配置 schema 与统一编排
  → 安装包、SBOM、安全与发布门禁
```

这个顺序先建立可信计算闭环，再改善外观和扩展功能，能最大限度减少返工。
