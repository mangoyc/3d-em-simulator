# AI-EM Simulator

**AI 辅助的三维腔体电磁本征模仿真系统。**

面向三维封闭腔体本征模分析的有限元仿真项目：以 C++17 为数值核心，提供 Python API、命令行编排、Nédélec 棱边元离散、外部 Gmsh 网格适配，以及 PETSc/SLEPc 生产求解后端的演进架构。

项目中的 AI 层负责把自然语言需求转换为可审阅、可确认的仿真执行计划，并编排 `geometry → mesh → material → discretize → solve → post → verify` 流水线；Maxwell 方程、有限元离散和本征值求解仍由确定性数值算法完成。当 LLM 不可用时，可直接使用 Recipe YAML 或底层 Python/C++ 接口运行。

> **项目状态：v0.1.0-alpha / 技术预览。** 当前最可信路径是矩形 PEC 真空腔参考计算与 TE101 解析验证。真实 OCCT STEP/BREP、大规模 SLEPc 端到端、多区域材料和工业级 Q 因子仍在工程化过程中。请勿将当前版本直接用于安全关键或认证设计。

## 计算目标

项目求解频域 Maxwell 腔体本征值问题：

\[
\nabla\times\left(\mu^{-1}\nabla\times\mathbf E\right)
=\omega^2\varepsilon\mathbf E,
\qquad
\mathbf n\times\mathbf E=0.
\]

离散后得到：

\[
A\mathbf x=\lambda B\mathbf x,
\qquad
\lambda=(\omega/c)^2.
\]

输出包括谐振频率、模式场、Q/能量派生量、VTK/JSON 产物和解析基准报告。

## 当前架构

```text
geometry → mesh → material → discretize → solve → post → verify
```

核心模块位于 `core/`，Python 门面位于 `core/python/cavity/`，CLI 位于 `cli/`，示例位于 `examples/` 和 `demo_te101.py`。

## 快速体验

无需 C++ 编译即可运行教学流程：

```powershell
$env:PYTHONUTF8 = '1'
python .\demo_te101.py
```

该示例使用解析解演示完整产物流，不等同于有限元生产结果。预期矩形腔 TE101 频率约为：

```text
6.245676208 GHz
```

完整 Windows/G 盘环境：

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\activate_env.ps1
.\scripts\verify_environment.ps1
```

详细构建、依赖版本和异机部署步骤见 [部署说明](docs/04_deployment_windows_g_drive.md)。

## 文档

- [完整文档导航](docs/README.md)
- [项目背景与范围](docs/01_project_background_and_scope.md)
- [麦克斯韦方程、弱形式与棱边有限元](docs/02_em_fem_fundamentals.md)
- [系统架构与设计取舍](docs/03_architecture_and_design.md)
- [Windows/G 盘部署](docs/04_deployment_windows_g_drive.md)
- [配置和 Python/CLI 接口](docs/05_configuration_reference.md)
- [示例与工作流](docs/06_examples_and_workflows.md)
- [测试、验证与排障](docs/07_testing_validation_and_troubleshooting.md)
- [商用化路线](docs/08_commercialization_and_roadmap.md)
- [GitHub 发布与盈利模式](docs/09_github_publication_and_business_model.md)

## 主要依赖

| 组件 | 用途 | 当前边界 |
|---|---|---|
| OpenCASCADE | CAD/STEP/BREP | 已安装；真实几何链路尚待完成 |
| Gmsh | 三维网格 | 外部 CLI/进程，不链接进核心 |
| PETSc/SLEPc | 稀疏并行特征值求解 | 当前以独立 MSYS2/MinGW worker 为目标 |
| pybind11 | C++/Python 绑定 | MSVC 主工具链 |
| NumPy/SciPy | Python 数值与过渡求解 | 需锁定生产依赖版本 |

固定版本与哈希见 `dependencies.lock.json`。第三方组件保留各自许可证；本项目许可证不重新授权第三方软件。

## 许可证

Copyright © 2026 mango。

本项目是**源码可见软件**，不是 OSI 认证的开源软件：

- 个人学习、教学、学生和符合条件的非商业研究：依据 [PolyForm Noncommercial License 1.0.0](LICENSE) 免费使用；
- 企业研发、收费项目、产品集成、SaaS、OEM 或其他商业用途：必须取得单独书面商业许可；
- 商业授权联系：`jackyang28@gmail.com`。

详情见 [NOTICE](NOTICE) 和 [商业授权说明](COMMERCIAL-LICENSE.md)。

## 贡献与安全

- 提交问题或贡献前阅读 [CONTRIBUTING.md](CONTRIBUTING.md)；
- 双授权项目的外部代码在合并前需要完成贡献者许可确认；
- 安全漏洞请按 [SECURITY.md](SECURITY.md) 私密报告；
- 社区与商业支持边界见 [SUPPORT.md](SUPPORT.md)。

## 引用

学术工作使用本项目时，请使用仓库中的 [CITATION.cff](CITATION.cff)，并根据实际使用的 Gmsh、PETSc/SLEPc 等第三方组件引用其官方论文。
