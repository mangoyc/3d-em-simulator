# 03 系统架构与设计说明

## 1. 架构目标

系统不是只为了“算出一次 TE101”，而是要逐步成为可验证、可扩展、可部署、可维护的工程平台。架构需要同时满足：

- 数值核心性能和类型安全；
- 对初学者友好的 Python API；
- 几何、网格、求解后端可以替换；
- 中间产物可审计、可复现；
- 开源许可证边界清晰；
- 小规模参考路径无需重型依赖；
- 大规模生产路径能接入稀疏并行求解器；
- 每一阶段可以独立测试和诊断。

## 2. 系统上下文

```mermaid
flowchart LR
    U["用户 / 应用工程师"] --> P["Python CavityDesign / CLI / Recipe"]
    P --> O["流程编排与产物管理"]
    O --> C["C++ 数值核心"]
    O --> G["Gmsh 独立进程"]
    O --> W["PETSc/SLEPc Solver Worker"]
    C --> F["JSON / MSH / NPZ / VTK / 报告"]
    G --> F
    W --> F
    F --> V["验证、可视化、归档、回归测试"]
```

这里最重要的不是图中组件数量，而是边界：

- Python 门面负责易用性，不复制有限元核心算法；
- Gmsh 通过文件和进程调用隔离；
- MSYS2/MinGW 的 SLEPc worker 与 MSVC 主程序不直接 ABI 混链；
- 所有外部工具结果都转换为内部明确契约。

## 3. 分层架构

### 3.1 入口层

入口包括：

- C++ CLI：适合自动化、最小依赖和部署诊断；
- Python `CavityDesign`：适合交互建模、参数扫描和教学；
- Recipe：适合可复现批处理；
- skills 脚本：适合把阶段能力包装成独立任务。

入口层只解释用户意图，不应该实现第二套物理算法。

### 3.2 编排层

编排层负责：

- 校验输入；
- 建立运行目录和 run id；
- 按依赖关系执行阶段；
- 记录状态、耗时、日志、版本与产物；
- 失败时停止下游步骤；
- 汇总验证门禁。

[当前实现] C++ `core/orch` 实际是固定线性流水线：

```text
geo → mesh → material → discretize → solve → post → verify
```

源码注释称为 DAG，但尚未具备通用 DAG 节点、依赖解析、缓存键、重试策略或并行调度。因此文档中应称其为“固定流水线编排器”。

[目标设计] 将来只有在确实需要分支、参数扫描、缓存和多后端时，才演进为真正 DAG，不宜过早引入复杂调度框架。

### 3.3 领域核心层

| 模块 | 输入 | 输出 | 核心责任 |
|---|---|---|---|
| `core/common` | 数值数组 | 矩阵工具/参考算法 | 公共数学基础 |
| `core/geo` | 几何规格 | BREP、包围盒、拓扑元数据 | 几何建模与导入 |
| `core/mesh_parse` | MSH/盒体规格 | 节点、四面体、边界实体 | 网格解析和参考网格 |
| `core/material` | 材料参数与区域 | 材料库 | 材料数据标准化 |
| `core/discretize` | 网格、材料、边界 | 稀疏 A/B、DOF 映射 | 棱边元有限元装配 |
| `core/solve` | A/B、目标模态数 | 本征值、本征向量、状态 | 广义特征值求解 |
| `core/post` | 模态、网格、材料 | 频率、Q、VTK、JSON | 场重构和派生量 |
| `core/verify` | 后处理结果、基准 | 误差与 gate | 数值验收 |
| `core/orch` | 运行配置 | 全流程报告 | 阶段协调 |

每个模块都应遵循“输入契约—纯计算—输出契约”的结构。文件写入、日志和外部进程应尽量留在边界层，避免算法代码难以测试。

### 3.4 适配层

适配层处理外部世界的差异：

- Gmsh CLI 调用与退出码；
- `.msh` 版本和实体标签；
- OCCT 的 CAD 类型到内部几何契约；
- SLEPc/PETSc 的矩阵、MPI 和错误码；
- pybind11 的 C++/Python 类型转换；
- 可视化工具所需文件格式。

适配层必须把外部异常转换为项目自己的结构化错误，不能让一串难懂的第三方日志成为唯一错误信息。

## 4. 为什么选择 C++17 + Python

### 4.1 C++17 的价值

- 适合有限元单元循环和稀疏矩阵装配；
- 与 OCCT、PETSc/SLEPc 等工程库接口成熟；
- 可构建独立 CLI 和本地库；
- 静态类型有利于稳定数据契约；
- C++17 的 `filesystem`、RAII 和标准容器足以支撑核心工程化。

### 4.2 Python 的价值

- 降低应用工程师使用门槛；
- 便于参数扫描、数据分析、绘图和自动报告；
- Scipy 可作为中型问题的过渡求解后端；
- 适合组织教学示例与快速实验。

### 4.3 不把所有东西都写在 Python 的原因

纯 Python 能快速原型，但大规模单元装配、几何内核集成、长期 ABI/API 稳定性和可控发布更适合 C++ 核心。反过来，若所有交互和业务编排都写在 C++ 中，用户体验和开发效率会下降。因此两层各做擅长的事。

## 5. 为什么采用棱边元和广义特征值架构

电场属于 \(H(\mathrm{curl})\)，跨单元自然连续的是切向分量。Nédélec 棱边元恰好编码这种连续性，并与 Maxwell 的微分结构相容。

离散后得到统一的：

\[
A x=\lambda Bx.
\]

这带来几个工程优势：

- 装配与求解解耦；
- 参考稠密求解、Scipy、SLEPc 可以复用同一矩阵契约；
- 矩阵性质可以单独测试；
- 求解结果能通过残差统一验收；
- 后续加入多材料、高阶元时，主要影响装配而不必重写入口。

## 6. 几何与网格的双路径设计

### 6.1 参考盒网格器

[当前实现] 内置盒体网格器可以把规则长方体划分为四面体。其优点是：

- 不依赖 Gmsh；
- 测试确定性高；
- 适合矩形腔解析基准；
- 可在 CI 中快速运行。

它不适合复杂曲面、局部加密、真实 CAD 或高质量生产网格。

### 6.2 Gmsh 外部网格器

[已验证] Gmsh 4.15.2 已作为独立可执行程序部署并能生成四面体网格。选择 CLI/文件边界的原因：

- 避免把 Gmsh 库直接链接进闭源核心；
- 工具升级和替换更独立；
- 失败日志和生成文件可单独复现；
- 主程序不需要承受 Gmsh ABI 变化。

[限制] 当前 `core/geo` 输出的是 mock 文本 BREP，不是 OCCT 原生 BREP；因此把它交给 Gmsh 并不能形成真实通用 CAD 链路。

### 6.3 OCCT 的位置

OCCT 应负责：

- 参数化实体构造；
- STEP/IGES 导入；
- 布尔运算、修复、缝合；
- 包围盒、体/面拓扑和持久化标识；
- 输出原生 BREP 或 STEP 给网格器。

[当前实现] vcpkg 中 OCCT 7.9.1 已安装，CMake 可以检测/链接，但 `core/geo/src/builder.cpp` 仍是占位实现，`import_step` 返回失败。依赖可用不等于功能已经接通。

## 7. 求解器的三级策略

### 7.1 C++ 参考求解器

[当前实现] 将 COO 矩阵转稠密，使用 Cholesky 把广义对称本征问题化为标准问题，再用 Jacobi 旋转求解。它过滤接近零的梯度模。

- 优点：无外部重型依赖、算法透明、适合单元测试。
- 限制：时间和内存为稠密复杂度，硬限制 `ndof <= 1500`。

### 7.2 Python/Scipy 过渡后端

[当前实现] Python facade 在参考求解器不适用或失败时可调用 `scipy.sparse.linalg.eigsh`，使用基于几何估计的谱 shift。

- 优点：快速提供中等规模能力；
- 限制：部署仍依赖 Python/Scipy，错误和内存管理不如专用生产 worker 可控。

### 7.3 PETSc/SLEPc 生产后端

[已验证] PETSc 3.25.1 与 SLEPc 3.25.0 已在 `G:\program\msys64` 的 MinGW64 环境中通过真实本征值烟雾测试。

[目标设计] 由于主程序使用 MSVC，推荐建立独立 solver worker：

```text
MSVC 主程序
  ├─ 写入矩阵包 + solve_request.json
  ├─ 启动/调用 MinGW SLEPc worker
  └─ 读取 solve_result.json + eigenvectors + 日志
```

这样避免 CRT、C++ ABI、MPI 和运行库混用。worker 还应负责：

- 初始化/结束 SLEPc；
- 接收目标频段、模式数、容差、最大迭代；
- 配置 EPS/ST/KSP/PC；
- 处理 nullspace；
- 输出每个特征对残差与收敛原因；
- 使用明确版本化的文件或 RPC 协议。

## 8. 数据契约设计

### 8.1 契约必须包含什么

每类产物至少应包含：

- `schema_version`；
- `run_id`；
- 生成模块和软件版本；
- 输入摘要/哈希；
- 单位和约定；
- 数据尺寸与计数；
- 成功/失败状态；
- 警告；
- 产物路径和 SHA-256；
- 开始/结束时间与耗时。

### 8.2 建议的核心产物

| 产物 | 作用 |
|---|---|
| `geometry.brep` / `.step` | 几何交换 |
| `geometry_meta.json` | 包围盒、体/面、单位、标签 |
| `mesh.msh` | 网格交换 |
| `mesh_meta.json` | 节点/单元/边界、质量统计 |
| `material.json` | 材料参数和区域映射 |
| `matrices.npz` 或二进制矩阵包 | A、B、DOF、方向与边界映射 |
| `solve_request.json` | 求解器参数 |
| `modes.json` | 本征值、频率、残差、模式元数据 |
| `post_summary.json` | Q、能量和场统计 |
| `field.vtk` | 场可视化 |
| `verify_report.json` | 基准、误差、收敛和门禁 |
| `run_manifest.json` | 全运行依赖、配置、版本、哈希 |

### 8.3 为什么使用文件化产物

- 可从失败阶段重新开始；
- 可以用独立工具复核；
- 便于跨编译器/跨进程；
- 有利于缓存和审计；
- 调试时能看到模块真正交换了什么。

生产环境应避免大矩阵反复 JSON 序列化，可使用 NPZ、PETSc Binary/HDF5 或自定义版本化二进制；JSON 只保存元数据。

## 9. 状态与错误模型

建议统一错误结构：

```json
{
  "ok": false,
  "code": "SOLVER_NOT_CONVERGED",
  "stage": "solve",
  "message": "No requested eigenpairs converged",
  "details": {
    "requested": 6,
    "converged": 0,
    "iterations": 500,
    "target_hz": 6200000000.0
  },
  "remediation": "Refine target shift or change KSP/PC settings"
}
```

错误码应稳定，文字可本地化。外部进程必须捕获：

- 可执行文件不存在；
- 超时；
- 非零退出码；
- 输出文件缺失或 schema 不兼容；
- 运行库/DLL 缺失；
- 求解未收敛；
- 结果含 NaN/Inf。

## 10. 安全边界

[当前风险] 部分适配代码使用 `std::system` 或 Python `shell=True` 拼接命令。若参数来自不可信用户，可能产生命令注入。

[目标设计]：

- 只使用参数数组式进程 API；
- 不经 shell 解释；
- 对路径做规范化和允许根目录校验；
- 对文件名使用内部生成的 run id；
- 设置 CPU、内存、文件大小和超时限制；
- worker 使用低权限账户；
- 日志不输出密钥或用户敏感路径；
- 上传 CAD 进行恶意文件和解压炸弹检查。

## 11. 可复现性与缓存

一次运行的缓存键不应只由 recipe 文件名组成。建议：

```text
cache_key = SHA256(
  normalized_input
  + geometry_hash
  + mesh_settings
  + material_settings
  + solver_settings
  + executable_versions
  + schema_versions
)
```

浮点配置需使用规范化序列化，避免 `0.03` 与 `3e-2` 产生不必要的不同缓存。缓存命中前仍要核对产物哈希和 schema 版本。

## 12. 当前架构问题清单

| 问题 | 影响 | 优先级 |
|---|---|---|
| OCCT 仅“安装/检测”，真实几何未实现 | STEP/曲面链路不可用 | P0 |
| SLEPc 未与主程序形成稳定 worker 契约 | 大网格无法走生产求解 | P0 |
| C++/Python/skills 有多套编排 | 行为漂移、重复维护 | P0 |
| 材料区域映射不完整 | 多介质结果不可信 | P0 |
| 后处理边方向契约存在漂移风险 | 场和 Q 可能错误 | P0 |
| verify 主要按最近频率匹配 | 简并/模式交换时误判 | P1 |
| 顶层 CTest 未正确发现子测试 | CI 可能假绿 | P0 |
| 配置 schema 过于简化 | 难以版本化和严格校验 | P1 |
| 外部命令存在 shell 拼接 | 商用安全风险 | P0 |

## 13. 推荐的目标组件图

```mermaid
flowchart TB
    API["CLI / Python SDK / Service API"] --> APP["Application Service"]
    APP --> RUN["Run Manager + Schema Validation"]
    RUN --> GEO["Geometry Service: OCCT"]
    RUN --> MESH["Mesh Adapter: Gmsh Process"]
    RUN --> ASM["FEM Assembly Core"]
    RUN --> SOL["Solver Client"]
    SOL --> REF["Reference Solver"]
    SOL --> SCI["Scipy Adapter"]
    SOL --> SLP["SLEPc Worker"]
    RUN --> POST["Post + Verification"]
    RUN --> ART["Artifact Store + Manifest"]
    ART --> OBS["Logs / Metrics / Reports"]
```

主线原则是：一个权威编排层、多个可替换后端、稳定版本化契约、所有计算可追溯。
