# 04 Windows 商用工程化部署说明（依赖放置于 G 盘）

## 1. 部署目标与已验证基线

本章目标是在 C 盘空间有限的 Windows 机器上，将大部分第三方依赖放到：

```text
G:\program
├─ cavity-deps
│  ├─ gmsh
│  │  └─ gmsh-4.15.2-Windows64
│  └─ vcpkg
└─ msys64
```

项目源码位于：

```text
G:\proj\3D腔体仿真系统
```

[已验证] 当前环境基线：

| 组件 | 版本/修订 | 安装位置 |
|---|---|---|
| Gmsh | 4.15.2 | `G:\program\cavity-deps\gmsh\gmsh-4.15.2-Windows64` |
| vcpkg | commit `ef7dbf94...5ea0` | `G:\program\cavity-deps\vcpkg` |
| OpenCASCADE | 7.9.1 x64-windows | vcpkg installed tree |
| GTest | 1.17.0#1 | vcpkg installed tree |
| pybind11 | 2.13.6 | vcpkg installed tree |
| MSYS2 | snapshot 20260611 | `G:\program\msys64` |
| PETSc | 3.25.1-1 | MSYS2 MinGW64 |
| SLEPc | 3.25.0-2 | MSYS2 MinGW64 |
| GCC | 16.1.0-5 | MSYS2 MinGW64 |

精确版本和 SHA-256 见根目录 `dependencies.lock.json`。

## 2. 哪些内容仍可能占用 C 盘

即使大依赖位于 G 盘，以下项目通常仍在 C 盘：

- Visual Studio Installer 和部分 MSVC/Windows SDK 组件；
- 用户临时目录 `%TEMP%`；
- NuGet、pip 或编译器缓存；
- 用户配置、注册表和系统 DLL；
- Codex/IDE 自身缓存。

建议：

- 构建目录、下载缓存、vcpkg downloads/buildtrees/packages 均放 G 盘；
- 在安装或构建大依赖前检查 `%TEMP%`；
- 不随意移动已由 Visual Studio Installer 管理的组件；
- 为 G 盘预留至少 15–30 GB，生产构建和符号包可能需要更多。

## 3. 工具链隔离规则

本项目 Windows 上有两套工具链：

### 3.1 MSVC 主工具链

用于构建：

- C++ 核心；
- CLI；
- pybind11 扩展；
- OCCT 集成；
- GTest。

依赖由 vcpkg `x64-windows` 提供。

### 3.2 MSYS2/MinGW64 求解工具链

用于：

- PETSc；
- SLEPc；
- 未来独立 solver worker。

### 3.3 绝对不要直接混合

不要在同一个 MSVC 可执行程序中直接链接 MinGW64 的 PETSc/SLEPc DLL。风险包括：

- C/C++ ABI 不兼容；
- 不同 CRT 的内存申请/释放冲突；
- 异常、线程和文件描述符语义差异；
- MPI/Fortran 运行时冲突；
- 难以打包和支持。

正确方式是进程隔离，通过文件或版本化 RPC 交换矩阵和结果。

## 4. 已有环境的最快启动方式

在项目根目录打开 PowerShell：

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\activate_env.ps1
.\scripts\verify_environment.ps1
```

`activate_env.ps1` 只修改当前 PowerShell 进程：

- 设置 `GMSH_EXE`；
- 设置 `VCPKG_ROOT`；
- 设置 `CAVITY_MSYS2_ROOT`；
- 把 Gmsh 和 vcpkg 运行库加入当前 `PATH`；
- 清除当前进程的 `PETSC_DIR`/`SLEPC_DIR`，避免误混进 MSVC CMake。

关闭 PowerShell 后这些设置不会永久保留，这是有意设计，便于环境隔离和复现。

## 5. 在另一台机器上完整部署

### 5.1 前置条件

准备：

- Windows 10/11 x64；
- G 盘或替代数据盘；
- Visual Studio 2022，安装“使用 C++ 的桌面开发”；
- Windows 10/11 SDK；
- CMake 3.20+；
- Ninja；
- Git；
- Python 3.10+（建议使用项目固定版本的虚拟环境）；
- PowerShell 5.1+ 或 PowerShell 7。

检查命令：

```powershell
cmake --version
ninja --version
git --version
python --version
```

### 5.2 创建目录

```powershell
New-Item -ItemType Directory -Force G:\program\cavity-deps | Out-Null
New-Item -ItemType Directory -Force G:\proj | Out-Null
```

### 5.3 部署 Gmsh

下载官方 Windows 64 位归档 `gmsh-4.15.2-Windows64.zip`，验证：

```powershell
Get-FileHash .\gmsh-4.15.2-Windows64.zip -Algorithm SHA256
```

预期 SHA-256：

```text
A8208B56AEDEE3434907A893E303422ACACD9003140766E09F2ABBC664BA7157
```

解压至：

```text
G:\program\cavity-deps\gmsh\gmsh-4.15.2-Windows64
```

验证：

```powershell
& G:\program\cavity-deps\gmsh\gmsh-4.15.2-Windows64\gmsh.exe --version
```

### 5.4 部署 vcpkg 与 MSVC 依赖

```powershell
git clone https://github.com/microsoft/vcpkg.git G:\program\cavity-deps\vcpkg
Set-Location G:\program\cavity-deps\vcpkg
git checkout ef7dbf94b9198bc58f45951adcf1f041fcbc5ea0
.\bootstrap-vcpkg.bat -disableMetrics
.\vcpkg.exe install opencascade:x64-windows gtest:x64-windows pybind11:x64-windows
```

为减少 C 盘占用，可在安装前为当前会话设置：

```powershell
$env:VCPKG_DOWNLOADS = 'G:\program\cavity-cache\vcpkg-downloads'
$env:VCPKG_DEFAULT_BINARY_CACHE = 'G:\program\cavity-cache\vcpkg-binary'
```

生产团队应把这些路径写入受控的构建代理配置，不要依赖每个开发者手动输入。

### 5.5 部署 MSYS2

下载 `msys2-base-x86_64-20260611.sfx.exe`，SHA-256 应为：

```text
C105946E64E08F099AC0E4647461CE762B95333AD211777666476A9A41451D65
```

解压/安装至：

```text
G:\program\msys64
```

首次运行后更新基础系统。MSYS2 通常要求先完成核心更新、关闭 shell，再重新运行完整更新：

```powershell
& G:\program\msys64\usr\bin\bash.exe -lc "pacman -Syu --noconfirm"
& G:\program\msys64\usr\bin\bash.exe -lc "pacman -Su --noconfirm"
```

安装求解依赖：

```powershell
& G:\program\msys64\usr\bin\bash.exe -lc `
  "export PATH=/mingw64/bin:/usr/bin:`$PATH; pacman -S --needed --noconfirm mingw-w64-x86_64-gcc mingw-w64-x86_64-pkgconf mingw-w64-x86_64-petsc mingw-w64-x86_64-slepc"
```

如果所在网络访问官方镜像困难，可配置企业制品代理或可信国内镜像，但必须保留包签名校验和版本锁定。

### 5.6 不要使用旧的 Conda 路径安装 PETSc/SLEPc

[限制] 仓库旧脚本 `scripts/install_petsc_slepc.ps1` 中关于 conda-forge Windows 原生包的假设不可靠，也不是本次已验证路径。新环境应以本章的 MSYS2/MinGW64 路径为准，直到旧脚本被正式替换并通过 CI 验证。

## 6. 获取源码和初始化 Python 环境

```powershell
Set-Location G:\proj
$repositoryUrl = '请替换为实际 Git 仓库地址'
git clone $repositoryUrl '3D腔体仿真系统'
Set-Location 'G:\proj\3D腔体仿真系统'
python -m venv G:\program\cavity-venvs\cavity-dev
& G:\program\cavity-venvs\cavity-dev\Scripts\Activate.ps1
python -m pip install --upgrade pip
```

然后依据项目锁定的 Python 依赖文件安装。若仓库尚未提供完全锁定的 requirements/lock 文件，应先补齐再做商用部署，不能用“安装最新版本”作为生产策略。

## 7. 构建 MSVC 主程序

先激活项目环境：

```powershell
.\scripts\activate_env.ps1
```

在 Visual Studio Developer PowerShell 中配置：

```powershell
cmake -S . -B build-release -G Ninja `
  -DCMAKE_BUILD_TYPE=Release `
  -DCMAKE_TOOLCHAIN_FILE="$env:VCPKG_ROOT\scripts\buildsystems\vcpkg.cmake" `
  -DCAVITY_BUILD_TESTS=ON
```

构建：

```powershell
cmake --build build-release --parallel
```

如果普通 PowerShell 找不到 `cl.exe`，说明没有进入 MSVC 开发者环境。可以从开始菜单打开 “Developer PowerShell for VS 2022”，或通过 Visual Studio 的 DevShell 模块初始化。

## 8. 环境验收

运行：

```powershell
.\scripts\verify_environment.ps1
```

脚本应检查：

1. Gmsh 版本为 4.15.2；
2. Gmsh 能实际生成四面体 `.msh`；
3. vcpkg 中存在 OCCT/GTest/pybind11；
4. MSYS2 中存在 PETSc/SLEPc；
5. 能编译并运行一个 SLEPc 本征值程序。

验收不能只检查目录存在，因为“文件在磁盘上”无法证明 DLL、运行库和求解功能可用。

## 9. 构建与运行时环境分离

建议维护三个入口脚本：

- `activate_dev.ps1`：编译器、vcpkg、Python 开发依赖；
- `activate_runtime.ps1`：只包含程序运行所需路径；
- `activate_solver_worker.ps1`：只用于 MSYS2/MinGW SLEPc worker。

生产安装包不应暴露完整编译环境，也不应要求最终用户安装 Visual Studio。

## 10. 离线和企业内网部署

商用交付常常无法直接联网。建议建立内部制品库，保存：

- Gmsh 官方归档和许可证；
- MSYS2 基础包和所需 pacman 包快照；
- vcpkg 固定 commit、源码归档和 binary cache；
- Python wheelhouse；
- 自己构建的主程序、solver worker、PDB/符号包；
- SBOM、NOTICE、SHA-256 清单和签名。

离线安装流程应只从内部制品库读取，并在安装前验证哈希和数字签名。

## 11. 生产部署形态建议

### 11.1 桌面单机版

- MSVC 主程序和 Python SDK；
- Gmsh 作为随附或单独安装的外部工具；
- SLEPc worker 作为独立子进程；
- 每次运行独立工作目录；
- 本地日志和诊断包。

### 11.2 计算服务版

- API 服务只接收参数和文件；
- 队列调度隔离的计算 worker；
- CAD/网格/求解各自资源限额；
- 对象存储保存产物；
- 数据库保存运行元数据；
- 镜像或 VM 固化依赖；
- 用户与项目级访问控制。

当前项目更接近桌面单机 Alpha，应先把单机包做稳定，再扩展服务化。

## 12. 卸载与空间回收

依赖都集中在 G 盘后，卸载可按目录和制品清单进行，但不要在程序运行中直接删除。建议步骤：

1. 关闭 IDE、Python、Gmsh 和 worker；
2. 备份项目数据与许可证材料；
3. 删除构建目录和可再生成缓存；
4. 通过包管理器卸载受管理组件；
5. 最后删除独立归档解压目录；
6. 检查用户/系统环境变量中是否残留路径。

生产安装器应记录自己创建的每个文件和环境变量，支持可审计卸载，而不是要求用户手工清目录。
