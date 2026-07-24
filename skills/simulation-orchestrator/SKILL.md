---
name: "simulation-orchestrator"
description: "AI-driven electromagnetic cavity simulation orchestrator with natural language interface"
version: "0.1.0"
allowed-tools:
  - Read
  - Write
  - Bash
  - Glob
metadata:
  author: "cavity-team"
  license: "BSD-3-Clause"
---

# Simulation Orchestrator Skill

AI 驱动的电磁腔体仿真编排器，通过自然语言接口接受用户需求，生成执行计划，
经用户确认后协调子 skill 按 DAG 拓扑序执行。

## 支持的仿真类型

### 矩形腔体 (Rectangular Cavity)

- **type**: `box`
- **参数**:
  | 参数名 | 类型   | 默认值 | 有效范围       | 说明         |
  |--------|--------|--------|----------------|--------------|
  | w      | number | 无     | > 0 (米)       | 宽度 (x 方向) |
  | h      | number | 无     | > 0 (米)       | 高度 (y 方向) |
  | d      | number | 无     | > 0 (米)       | 深度 (z 方向) |

- **示例自然语言提示**:
  - "模拟一个 3cm × 2cm × 4cm 的矩形腔体，求前 6 个模式的谐振频率"
  - "分析宽 30mm 高 20mm 深 40mm 的矩形谐振腔 TE101 模式"

### 圆柱腔体 (Cylindrical Cavity)

- **type**: `cylinder`
- **参数**:
  | 参数名 | 类型   | 默认值 | 有效范围       | 说明         |
  |--------|--------|--------|----------------|--------------|
  | r      | number | 无     | > 0 (米)       | 半径         |
  | h      | number | 无     | > 0 (米)       | 高度         |

- **示例自然语言提示**:
  - "计算半径 15mm 高度 30mm 圆柱腔体的 TM010 模式频率"
  - "仿真一个 r=0.02m h=0.05m 的圆柱形谐振腔"

### STEP 导入 (STEP Import)

- **type**: `step`
- **参数**:
  | 参数名    | 类型   | 默认值 | 有效范围         | 说明              |
  |-----------|--------|--------|------------------|-------------------|
  | step_path | string | 无     | 有效文件路径     | STEP 文件路径     |

- **示例自然语言提示**:
  - "导入 models/waveguide.step 并计算其谐振模式"
  - "用 STEP 文件 /data/cavity.stp 进行电磁仿真分析"

## 子 Skill 列表

编排器按 DAG 拓扑序协调以下子 skill 执行：

```
geo → mesh → discretize → solve → post → verify
              ↑
           material
```

### geo

- **输入 artifact**: `input_geo.json` (JSON)
- **输出 artifact**: `geometry.brep` (B-rep), `geo_status.json` (JSON)
- **CLI 命令模板**: `python skills/geo/scripts/run_geo.py <input_geo.json> <run_dir>`

### mesh

- **输入 artifact**: `input_mesh.json` (JSON), `geometry.brep` (B-rep)
- **输出 artifact**: `mesh.msh` (Gmsh MSH), `mesh_meta.json` (JSON), `mesh_status.json` (JSON)
- **CLI 命令模板**: `python skills/mesh/scripts/run_mesh.py <input_mesh.json> <run_dir>`

### material

- **输入 artifact**: `input_material.json` (JSON)
- **输出 artifact**: `material.json` (JSON), `material_status.json` (JSON)
- **CLI 命令模板**: `python skills/material/scripts/run_material.py <input_material.json> <run_dir>`

### discretize

- **输入 artifact**: `input_discretize.json` (JSON), `mesh.msh` (MSH), `material.json` (JSON)
- **输出 artifact**: `matrices.npz` (NumPy sparse), `discretize_meta.json` (JSON), `discretize_status.json` (JSON)
- **CLI 命令模板**: `python skills/discretize/scripts/run_discretize.py <input_discretize.json> <run_dir>`

### solve

- **输入 artifact**: `input_solve.json` (JSON), `matrices.npz` (NumPy sparse)
- **输出 artifact**: `modes.json` (JSON), `solve_status.json` (JSON)
- **CLI 命令模板**: `python skills/solve/scripts/run_solve.py <input_solve.json> <run_dir>`

### post

- **输入 artifact**: `input_post.json` (JSON), `modes.json` (JSON), `mesh.msh` (MSH)
- **输出 artifact**: `field.vtk` (VTK), `post_summary.json` (JSON), `post_status.json` (JSON)
- **CLI 命令模板**: `python skills/post/scripts/run_post.py <input_post.json> <run_dir>`

### verify

- **输入 artifact**: `input_verify.json` (JSON), `post_summary.json` (JSON)
- **输出 artifact**: `verify_report.json` (JSON), `verify_status.json` (JSON)
- **CLI 命令模板**: `python skills/verify/scripts/run_verify.py <input_verify.json> <run_dir>`

## 确认工作流状态序列

编排器遵循以下状态机处理自然语言输入：

```
┌─────────────────────────────────────────────────────┐
│                                                     │
│  ┌──────────┐    ┌──────────┐    ┌──────────┐    ┌──────────┐
│  │ 生成计划  │───→│ 呈现用户  │───→│ 等待确认  │───→│   执行    │
│  │ Generate │    │ Present  │    │  Wait    │    │ Execute  │
│  │  Plan    │    │  Plan    │    │ Confirm  │    │          │
│  └──────────┘    └──────────┘    └──────────┘    └──────────┘
│       ↑                                │
│       └────────────────────────────────┘
│              用户拒绝/修改反馈
└─────────────────────────────────────────────────────┘
```

### 状态详情

#### 1. 生成计划 (Generate Plan)

- **进入条件**: 收到自然语言输入字符串（非 .yaml/.yml 文件路径），或从"等待确认"状态收到用户修改反馈
- **退出条件**: Execution_Plan 生成成功，转入"呈现用户"
- **行为**: 调用 Company_LLM 解析用户意图，生成包含 skill 序列及参数的 Execution_Plan
- **超时**: 30 秒内未获得 LLM 响应则报错并建议用户提供 Recipe_YAML

#### 2. 呈现用户 (Present Plan)

- **进入条件**: Execution_Plan 生成完毕
- **退出条件**: 计划摘要已输出，转入"等待确认"
- **行为**: 向用户展示计划摘要，包含：
  - Skill 调用序列
  - 各步骤关键参数
  - 预期输出产物列表

#### 3. 等待确认 (Wait Confirm)

- **进入条件**: 计划已呈现给用户
- **退出条件**:
  - 用户确认 → 转入"执行"
  - 用户拒绝/提供修改反馈 → 转入"生成计划"（迭代次数 +1）
  - 连续 5 轮未确认 → 终止流程，导出 Recipe_YAML 供手动编辑
- **行为**: 等待用户输入确认或修改意见

#### 4. 执行 (Execute)

- **进入条件**: 用户确认 Execution_Plan
- **退出条件**:
  - 所有 skill 执行成功 → 生成汇总报告
  - 某 skill 执行失败 → 立即停止后续 skill，生成失败报告
- **行为**:
  - 按 DAG 拓扑序逐个执行子 skill
  - 每个 skill 执行时输出状态转换行（pending → running → completed/failed）
  - Fail-fast：任一 skill 失败即终止后续执行
  - 结果写入 `work/<run_id>/orchestrator_report.txt`

### 拒绝与修改行为

当用户在"等待确认"状态拒绝或要求修改计划时：
1. 系统回退到"生成计划"状态
2. 将用户反馈文本作为附加上下文传入 Company_LLM
3. LLM 结合原始需求与用户反馈重新生成 Execution_Plan
4. 最多允许连续 5 轮修改迭代
5. 超过 5 轮未确认则终止并导出当前 Recipe_YAML

## 入口路由规则

- 输入以 `.yaml` 或 `.yml` 结尾 → 作为 Recipe_YAML 文件路径，跳过 NL 解析和确认，直接执行
- 其他输入 → 作为自然语言描述，进入确认工作流状态机

## 错误处理

| 错误场景 | 处理方式 |
|----------|----------|
| Company_LLM 不可用/超时 | 返回错误，建议用户直接提供 Recipe_YAML |
| 连续 5 轮未确认 | 终止计划生成，导出 Recipe_YAML |
| Skill 执行失败 | Fail-fast 停止后续 skill，生成失败报告 |
| Skill 执行超时 (>300s) | 终止 skill 进程，标记 failed |
| 输入 schema 验证失败 | 拒绝生成计划，报告缺失/无效参数 |
| DAG 存在环路 | 拒绝生成计划，报告构成环路的 skill |
