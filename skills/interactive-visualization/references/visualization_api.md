# Interactive Visualization API 文档

## 概述

Interactive Visualization Skill 提供三层可视化后端架构，按依赖复杂度递增排列。用户可根据环境和需求选择合适的后端。

## 三层后端架构

### 第一层: Plotly HTML（轻量零依赖预览）

**用途:** 快速生成可在浏览器中打开的交互式 HTML 文件，无需额外运行时环境。

**功能:**
- 3D 交互场景（旋转、缩放、平移）
- 半透明腔体网格外表面渲染（Mesh3d）
- 电场矢量锥形图（Cone plot）+ 场强颜色映射
- 多模式下拉切换（标注频率和 Q 因子）
- 模式信息面板

**输出:** `visualization.html`（自包含，通过 CDN 引入 plotly.js）

**支持的 operation:** `preview`

---

### 第二层: PyVista/VTK（高质量离线分析）

**用途:** 执行等值面、切片、流线、体绘制等高级可视化操作，输出高分辨率 PNG 截图。

**功能:**
- 等值面提取与渲染（isosurface）
- 任意平面切片场分布色图（slice）
- 矢量场流线积分与着色（streamline）
- 传递函数体绘制（volume）
- VTU 标准格式导出（export_vtu）

**输出:** PNG 截图（≥1920×1080）或 `.vtu` 文件

**支持的 operation:** `isosurface`, `slice`, `streamline`, `volume`, `export_vtu`

---

### 第三层: trame Web Interactive（全交互浏览器内可视化）

**用途:** 启动服务端渲染的 Web 可视化服务，在浏览器中提供 ParaView 级别的交互体验。

**功能:**
- 服务端 VTK 渲染（OSMesa 或 GPU）
- 浏览器内旋转、缩放
- 可拖动切片平面
- 等值面阈值滑动条
- 模式切换与场分量切换
- 模式形状动画播放
- JSON API 程序化控制

**输出:** Web 服务 URL（如 `http://localhost:8080`）

**支持的 operation:** `start_server`

---

## 输入格式

Skill 接受 JSON 格式的 `Visualization_Command`，完整 schema 见 `visualization_command_schema.json`。

### 字段说明

| 字段 | 类型 | 必需 | 默认值 | 说明 |
|------|------|------|--------|------|
| `run_dir` | string | ✅ | — | 仿真运行目录路径 |
| `backend` | string | ❌ | `"plotly"` | 后端选择: plotly / pyvista / trame |
| `operation` | string | ❌ | `"preview"` | 操作类型 |
| `mode` | string\|int | ❌ | — | 模式标签（如 "TE101"）或索引 |
| `params` | object | ❌ | — | 操作特定参数 |

### params 子字段

| 字段 | 类型 | 适用操作 | 说明 |
|------|------|----------|------|
| `field` | string | isosurface, slice, streamline, volume | 场名称: E_magnitude, Ex, Ey, Ez |
| `values` | number[]\|int | isosurface | 等值面值列表或自动数量 |
| `normal` | [nx, ny, nz] | slice | 切片平面法向量 |
| `origin` | [x, y, z] | slice | 切片平面原点 |
| `port` | int | start_server | trame 服务端口 (1024-65535, 默认 8080) |
| `resolution` | [w, h] | isosurface, slice, streamline, volume | PNG 分辨率 (默认 [1920, 1080]) |

---

## 输出格式

执行完成后，Skill 在 `run_dir` 下写入 `viz_status.json`:

### 成功时:
```json
{
  "result": "success",
  "artifacts": ["visualization.html"],
  "elapsed_s": 2.3
}
```

### trame 服务启动成功时:
```json
{
  "result": "success",
  "artifacts": [],
  "server_url": "http://localhost:8080",
  "pid": 12345,
  "elapsed_s": 1.5
}
```

### 失败时:
```json
{
  "result": "failed",
  "artifacts": [],
  "elapsed_s": 0.1,
  "error": "mesh.msh not found or invalid"
}
```

---

## 命令行用法

```bash
python scripts/run_visualize.py <command.json> <run_dir>
```

- `<command.json>`: Visualization_Command JSON 文件路径
- `<run_dir>`: 包含仿真结果的运行目录

---

## 依赖声明

### 必需依赖（Plotly 后端 + VTU 导出）

| 包 | 最低版本 | 用途 |
|----|----------|------|
| `plotly` | — | HTML 交互可视化生成 |
| `numpy` | — | 数值计算与数据处理 |
| `scipy` | — | 场数据插值 |

### 可选依赖（PyVista 离线后端）

| 包 | 最低版本 | 用途 |
|----|----------|------|
| `pyvista` | — | 高级 3D 可视化操作（等值面、切片、流线、体绘制） |
| `vtk` | — | 由 pyvista 安装时自动引入，VTK 渲染核心 |

### 可选依赖（trame Web 交互后端）

| 包 | 最低版本 | 用途 |
|----|----------|------|
| `trame` | ≥3.0 | Web 可视化框架 |
| `trame-vtk` | — | VTK 渲染组件，提供服务端渲染能力 |
| `trame-vuetify` | — | UI 控件组件（滑动条、下拉框等） |

### 依赖隔离原则

- **Plotly 后端**仅依赖 `plotly` + `numpy` + `scipy`，不引入 pyvista/vtk/trame
- **VTU 导出器**仅使用 Python 标准库 + `numpy`，不依赖 pyvista 或 vtk
- **PyVista 后端**缺失时仅影响 pyvista 操作，不影响 Plotly 和 VTU
- **trame 后端**缺失时仅影响 Web 交互服务，不影响 Plotly 和 PyVista

---

## 错误代码

| 错误信息 | 触发条件 |
|----------|----------|
| `"invalid run_dir"` | run_dir 缺失或指向不存在的目录 |
| `"mesh.msh not found or invalid"` | mesh.msh 文件缺失或格式无效 |
| `"modes.json not found"` | modes.json 文件缺失 |
| `"mode not found: <label>"` | 指定模式标签在 post_summary.json 中未找到 |
| `"mode index out of range"` | 指定模式索引超出有效范围 |
| `"pyvista not installed, please install: pip install pyvista"` | pyvista 后端被请求但未安装 |
| `"trame not installed, please install: pip install trame trame-vtk trame-vuetify"` | trame 后端被请求但未安装 |
| `"no available port in range"` | trame 端口探测全部失败 |

---

## trame JSON API

trame 服务启动后，可通过 JSON API 程序化控制视图状态:

```json
{
  "commands": [
    { "action": "set_mode", "params": { "mode": "TE101" } },
    { "action": "set_slice", "params": { "normal": [0, 0, 1], "origin": [0, 0, 0.02] } },
    { "action": "set_isosurface", "params": { "field": "E_magnitude", "value": 0.5 } },
    { "action": "set_camera", "params": { "position": [0.1, 0.1, 0.1], "focal_point": [0, 0, 0] } },
    { "action": "set_field_component", "params": { "component": "Ez" } },
    { "action": "screenshot", "params": { "filename": "snapshot.png" } }
  ]
}
```
