# 自然语言可视化指令示例

本文档列出 LLM 编排器可识别的自然语言可视化指令及其对应的 `Visualization_Command` JSON 映射。

---

## 1. Plotly 预览

### 示例指令

- "显示 TE101 模式的电场分布"
- "预览仿真结果"
- "查看所有模式的场分布"
- "生成可视化 HTML"

### 对应 JSON

```json
{
  "run_dir": "./runs/cavity_01",
  "backend": "plotly",
  "operation": "preview",
  "mode": "TE101"
}
```

```json
{
  "run_dir": "./runs/cavity_01",
  "operation": "preview"
}
```

---

## 2. 等值面 (Isosurface)

### 示例指令

- "绘制场强 0.5 的等值面"
- "显示 E_magnitude = 0.3 和 0.7 的等值面"
- "用 5 个等值面展示 TE101 模式的场分布"
- "绘制电场强度等值面"

### 对应 JSON

```json
{
  "run_dir": "./runs/cavity_01",
  "backend": "pyvista",
  "operation": "isosurface",
  "mode": "TE101",
  "params": {
    "field": "E_magnitude",
    "values": [0.5]
  }
}
```

```json
{
  "run_dir": "./runs/cavity_01",
  "backend": "pyvista",
  "operation": "isosurface",
  "mode": "TE101",
  "params": {
    "field": "E_magnitude",
    "values": [0.3, 0.7]
  }
}
```

```json
{
  "run_dir": "./runs/cavity_01",
  "backend": "pyvista",
  "operation": "isosurface",
  "mode": "TE101",
  "params": {
    "field": "E_magnitude",
    "values": 5
  }
}
```

---

## 3. 切片 (Slice)

### 示例指令

- "在 z=0.02 平面切片显示场分布"
- "沿 x 方向在中心位置切一刀"
- "显示 y=0 截面的电场"
- "在 [0,0,1] 法向、原点 [0,0,0.02] 处切片"

### 对应 JSON

```json
{
  "run_dir": "./runs/cavity_01",
  "backend": "pyvista",
  "operation": "slice",
  "mode": "TE101",
  "params": {
    "field": "E_magnitude",
    "normal": [0, 0, 1],
    "origin": [0, 0, 0.02]
  }
}
```

```json
{
  "run_dir": "./runs/cavity_01",
  "backend": "pyvista",
  "operation": "slice",
  "mode": 0,
  "params": {
    "field": "E_magnitude",
    "normal": [1, 0, 0],
    "origin": [0.05, 0, 0]
  }
}
```

---

## 4. 流线 (Streamline)

### 示例指令

- "显示电场流线"
- "绘制 TE101 模式的场流线图"
- "展示矢量场的流动方向"

### 对应 JSON

```json
{
  "run_dir": "./runs/cavity_01",
  "backend": "pyvista",
  "operation": "streamline",
  "mode": "TE101",
  "params": {
    "field": "E_magnitude"
  }
}
```

---

## 5. 体绘制 (Volume Rendering)

### 示例指令

- "TE101 模式体绘制"
- "对电场做体渲染"
- "用体绘制展示场强三维分布"

### 对应 JSON

```json
{
  "run_dir": "./runs/cavity_01",
  "backend": "pyvista",
  "operation": "volume",
  "mode": "TE101",
  "params": {
    "field": "E_magnitude"
  }
}
```

---

## 6. VTU 导出

### 示例指令

- "导出全部模式为 VTU 格式"
- "把 TE101 模式导出为 VTU 文件"
- "生成 ParaView 可打开的 VTU"
- "导出场数据为 VTK 格式"

### 对应 JSON

```json
{
  "run_dir": "./runs/cavity_01",
  "backend": "pyvista",
  "operation": "export_vtu"
}
```

```json
{
  "run_dir": "./runs/cavity_01",
  "backend": "pyvista",
  "operation": "export_vtu",
  "mode": "TE101"
}
```

---

## 7. trame 交互服务

### 示例指令

- "启动 Web 交互可视化服务"
- "开启浏览器内 3D 交互"
- "在端口 9090 启动可视化服务器"
- "启动 trame 交互"

### 对应 JSON

```json
{
  "run_dir": "./runs/cavity_01",
  "backend": "trame",
  "operation": "start_server"
}
```

```json
{
  "run_dir": "./runs/cavity_01",
  "backend": "trame",
  "operation": "start_server",
  "params": {
    "port": 9090
  }
}
```

---

## 映射规则摘要

| 自然语言关键词 | backend | operation |
|----------------|---------|-----------|
| 显示/预览/查看/HTML | plotly | preview |
| 等值面/isosurface | pyvista | isosurface |
| 切片/截面/slice | pyvista | slice |
| 流线/streamline | pyvista | streamline |
| 体绘制/体渲染/volume | pyvista | volume |
| 导出/VTU/ParaView | pyvista | export_vtu |
| 交互/Web/trame/服务器 | trame | start_server |

---

## 注意事项

- 未指定 `backend` 时默认使用 `plotly`
- 未指定 `mode` 时，Plotly 后端显示全部模式（带切换）；其他后端使用第一个模式
- `run_dir` 是唯一的必需字段，必须指向有效的仿真运行目录
- 自然语言中的数值（如 "z=0.02"）需由 LLM 解析为对应参数字段
