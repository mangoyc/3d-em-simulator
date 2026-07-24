#!/usr/bin/env python3
"""visualize.py — 3D 腔体仿真交互可视化工具。

使用 Plotly 在浏览器中渲染仿真结果:
- 四面体网格 3D 线框/面渲染
- 电场矢量场 (cone plot)
- 模式切换 (按钮)
- 频率/Q 因子信息面板

用法:
    python tools/visualize.py [run_dir]
    python tools/visualize.py work/demo_box_te101

如果不指定 run_dir，会先运行 demo_te101.py 生成数据再可视化。
"""

from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path
from typing import List, Tuple

import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

PROJECT_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# 数据加载
# ---------------------------------------------------------------------------


def load_mesh_msh(msh_path: str) -> Tuple[np.ndarray, np.ndarray]:
    """解析 MSH 2.2 文件，返回 (nodes, tets)。

    nodes: (N, 3) float64
    tets: (T, 4) int32 (0-based)
    """
    nodes = []
    tets = []
    section = None

    with open(msh_path, "r") as f:
        for line in f:
            line = line.strip()
            if line.startswith("$Nodes"):
                section = "nodes"
                continue
            elif line.startswith("$EndNodes"):
                section = None
                continue
            elif line.startswith("$Elements"):
                section = "elements"
                continue
            elif line.startswith("$EndElements"):
                section = None
                continue
            elif line.startswith("$"):
                section = None
                continue

            if section == "nodes":
                parts = line.split()
                if len(parts) == 1:
                    continue  # node count line
                if len(parts) >= 4:
                    nodes.append([float(parts[1]), float(parts[2]), float(parts[3])])

            elif section == "elements":
                parts = line.split()
                if len(parts) == 1:
                    continue  # element count line
                if len(parts) >= 3:
                    etype = int(parts[1])
                    if etype == 4:  # tetrahedron
                        ntags = int(parts[2])
                        base = 3 + ntags
                        if len(parts) >= base + 4:
                            tet = [int(parts[base + k]) - 1 for k in range(4)]
                            tets.append(tet)

    return np.array(nodes, dtype=np.float64), np.array(tets, dtype=np.int32)


def load_modes(modes_path: str) -> List[dict]:
    """加载 modes.json。"""
    with open(modes_path, "r") as f:
        data = json.load(f)
    return data["modes"]


def load_post_summary(summary_path: str) -> List[dict]:
    """加载 post_summary.json。"""
    with open(summary_path, "r") as f:
        data = json.load(f)
    return data["modes"]


# ---------------------------------------------------------------------------
# 网格几何计算
# ---------------------------------------------------------------------------


def compute_tet_centroids(nodes: np.ndarray, tets: np.ndarray) -> np.ndarray:
    """计算每个四面体的质心。返回 (T, 3)。"""
    return nodes[tets].mean(axis=1)


def compute_surface_triangles(tets: np.ndarray) -> np.ndarray:
    """从四面体提取外表面三角形。

    返回表面三角形索引 (F, 3) int32。
    """
    # 每个四面体有 4 个面; 外表面 = 只出现一次的面
    face_map = {}
    faces_of_tet = [
        (0, 1, 2), (0, 1, 3), (0, 2, 3), (1, 2, 3)
    ]

    for tet in tets:
        for f_idx in faces_of_tet:
            face = tuple(sorted([tet[f_idx[0]], tet[f_idx[1]], tet[f_idx[2]]]))
            if face in face_map:
                face_map[face] += 1
            else:
                face_map[face] = 1

    surface = []
    for face, count in face_map.items():
        if count == 1:
            surface.append(face)

    return np.array(surface, dtype=np.int32)


def compute_field_on_tets(modes: List[dict], tets: np.ndarray, nodes: np.ndarray) -> np.ndarray:
    """为每个模式生成每个四面体的伪电场向量 (用于可视化)。

    由于没有真实的 DOF→场映射（需要 C++ discretize 结果），
    使用解析解近似: 对于 TE_mnp 模式:
        E_x ∝ -cos(mπx/a) * sin(nπy/b) * sin(pπz/d)  (简化)
        E_y ∝  sin(mπx/a) * cos(nπy/b) * sin(pπz/d)
        E_z = 0 (for TE modes)

    返回 (n_modes, n_tets, 3)。
    """
    centroids = compute_tet_centroids(nodes, tets)
    n_tets = len(tets)
    n_modes = len(modes)

    # 获取腔体尺寸 (bounding box)
    bbox_min = nodes.min(axis=0)
    bbox_max = nodes.max(axis=0)
    dims = bbox_max - bbox_min
    a, b, d = dims[0], dims[1], dims[2]

    # 归一化坐标到 [0, a] × [0, b] × [0, d]
    rel = centroids - bbox_min

    fields = np.zeros((n_modes, n_tets, 3), dtype=np.float64)

    for mi, mode in enumerate(modes):
        label = mode.get("label", f"M{mi}")
        # 从 label 提取模式索引
        m_idx, n_idx, p_idx = 1, 0, 1  # 默认 TE101
        if len(label) >= 5 and label[2:].isdigit():
            m_idx = int(label[2])
            n_idx = int(label[3])
            p_idx = int(label[4])

        x = rel[:, 0]
        y = rel[:, 1]
        z = rel[:, 2]

        # TE mode 解析场分布 (简化)
        if a > 0 and b > 0 and d > 0:
            Ex = -(n_idx * math.pi / b) * np.cos(m_idx * math.pi * x / a) * \
                 np.sin(n_idx * math.pi * y / b) * np.sin(p_idx * math.pi * z / d)
            Ey = (m_idx * math.pi / a) * np.sin(m_idx * math.pi * x / a) * \
                 np.cos(n_idx * math.pi * y / b) * np.sin(p_idx * math.pi * z / d)
            Ez = np.zeros_like(x)

            # 归一化
            mag = np.sqrt(Ex**2 + Ey**2 + Ez**2)
            max_mag = mag.max()
            if max_mag > 0:
                scale = dims.max() * 0.3 / max_mag
                Ex *= scale
                Ey *= scale
                Ez *= scale

            fields[mi, :, 0] = Ex
            fields[mi, :, 1] = Ey
            fields[mi, :, 2] = Ez

    return fields


# ---------------------------------------------------------------------------
# Plotly 可视化
# ---------------------------------------------------------------------------


def create_mesh_trace(nodes: np.ndarray, surface_tris: np.ndarray,
                      opacity: float = 0.15, color: str = "lightblue") -> go.Mesh3d:
    """创建网格表面 Mesh3d trace。"""
    return go.Mesh3d(
        x=nodes[:, 0], y=nodes[:, 1], z=nodes[:, 2],
        i=surface_tris[:, 0], j=surface_tris[:, 1], k=surface_tris[:, 2],
        opacity=opacity,
        color=color,
        flatshading=True,
        name="腔体网格",
        showlegend=True,
        hoverinfo="skip",
    )


def create_wireframe_trace(nodes: np.ndarray, surface_tris: np.ndarray) -> go.Scatter3d:
    """创建网格线框 Scatter3d trace。"""
    # 提取唯一边
    edges = set()
    for tri in surface_tris:
        for i in range(3):
            a, b = tri[i], tri[(i + 1) % 3]
            edges.add((min(a, b), max(a, b)))

    xs, ys, zs = [], [], []
    for a, b in edges:
        xs.extend([nodes[a, 0], nodes[b, 0], None])
        ys.extend([nodes[a, 1], nodes[b, 1], None])
        zs.extend([nodes[a, 2], nodes[b, 2], None])

    return go.Scatter3d(
        x=xs, y=ys, z=zs,
        mode="lines",
        line=dict(color="rgba(50,50,50,0.3)", width=1),
        name="线框",
        showlegend=True,
        hoverinfo="skip",
    )


def create_field_cone_trace(centroids: np.ndarray, field: np.ndarray,
                            colorscale: str = "Hot") -> go.Cone:
    """创建电场矢量锥体 Cone trace。"""
    # 只显示场强 > 10% max 的锥体 (减少视觉混乱)
    mag = np.sqrt((field**2).sum(axis=1))
    threshold = mag.max() * 0.1
    mask = mag > threshold

    if mask.sum() == 0:
        mask = np.ones(len(centroids), dtype=bool)

    return go.Cone(
        x=centroids[mask, 0],
        y=centroids[mask, 1],
        z=centroids[mask, 2],
        u=field[mask, 0],
        v=field[mask, 1],
        w=field[mask, 2],
        colorscale=colorscale,
        sizemode="absolute",
        sizeref=0.003,
        showscale=True,
        colorbar=dict(title="E 场强度", x=1.02),
        name="电场",
        showlegend=True,
        opacity=0.9,
    )


def build_interactive_figure(
    nodes: np.ndarray,
    tets: np.ndarray,
    modes: List[dict],
    post_modes: List[dict],
    fields: np.ndarray,
) -> go.Figure:
    """构建带模式切换的交互式 3D 可视化 Figure。"""

    surface_tris = compute_surface_triangles(tets)
    centroids = compute_tet_centroids(nodes, tets)
    n_modes = len(modes)

    # 创建 figure
    fig = go.Figure()

    # 网格表面 (始终显示)
    fig.add_trace(create_mesh_trace(nodes, surface_tris))
    fig.add_trace(create_wireframe_trace(nodes, surface_tris))

    # 每个模式的电场锥体 (初始只显示第一个)
    for mi in range(n_modes):
        cone = create_field_cone_trace(centroids, fields[mi])
        cone.visible = (mi == 0)
        cone.name = f"E场 {post_modes[mi]['label']}" if mi < len(post_modes) else f"E场 M{mi}"
        fig.add_trace(cone)

    # 创建按钮切换模式
    buttons = []
    for mi in range(n_modes):
        # visibility: mesh + wireframe 始终可见, 只切换 cone traces
        visibility = [True, True] + [i == mi for i in range(n_modes)]

        pm = post_modes[mi] if mi < len(post_modes) else {}
        f_ghz = pm.get("f", modes[mi]["f"]) / 1e9
        q_total = pm.get("Q_total", 0)
        label = pm.get("label", f"M{mi}")

        buttons.append(dict(
            method="update",
            args=[{"visible": visibility}],
            label=f"{label}: {f_ghz:.3f} GHz (Q={q_total:.0f})",
        ))

    # 布局
    bbox_min = nodes.min(axis=0)
    bbox_max = nodes.max(axis=0)
    center = (bbox_min + bbox_max) / 2
    range_max = (bbox_max - bbox_min).max() * 0.6

    fig.update_layout(
        title=dict(
            text="3D 腔体电磁仿真 — 交互可视化",
            font=dict(size=18),
        ),
        scene=dict(
            xaxis=dict(title="X (m)", range=[center[0] - range_max, center[0] + range_max]),
            yaxis=dict(title="Y (m)", range=[center[1] - range_max, center[1] + range_max]),
            zaxis=dict(title="Z (m)", range=[center[2] - range_max, center[2] + range_max]),
            aspectmode="data",
            camera=dict(eye=dict(x=1.5, y=1.5, z=1.2)),
        ),
        updatemenus=[dict(
            type="dropdown",
            direction="down",
            x=0.02, y=0.98,
            xanchor="left", yanchor="top",
            buttons=buttons,
            showactive=True,
            bgcolor="rgba(255,255,255,0.9)",
            bordercolor="rgba(0,0,0,0.3)",
            font=dict(size=12),
        )],
        legend=dict(x=0.02, y=0.02, xanchor="left", yanchor="bottom"),
        margin=dict(l=0, r=0, t=50, b=0),
        width=1200,
        height=800,
    )

    # 添加注释 — 模式信息表
    info_text = "<b>谐振模式汇总</b><br>"
    info_text += "─" * 30 + "<br>"
    for mi, pm in enumerate(post_modes[:min(n_modes, 8)]):
        f_ghz = pm.get("f", 0) / 1e9
        q = pm.get("Q_total", 0)
        label = pm.get("label", f"M{mi}")
        info_text += f"{label}: {f_ghz:.4f} GHz, Q={q:.0f}<br>"

    fig.add_annotation(
        text=info_text,
        xref="paper", yref="paper",
        x=0.98, y=0.98,
        xanchor="right", yanchor="top",
        showarrow=False,
        font=dict(size=11, family="monospace"),
        bgcolor="rgba(255,255,255,0.85)",
        bordercolor="rgba(0,0,0,0.2)",
        borderwidth=1,
        borderpad=8,
    )

    return fig


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------


def main() -> int:
    # 确定 run_dir
    if len(sys.argv) > 1:
        run_dir = sys.argv[1]
    else:
        # 默认使用 demo 数据; 如果不存在则先生成
        run_dir = str(PROJECT_ROOT / "work" / "demo_box_te101")
        if not os.path.exists(os.path.join(run_dir, "mesh.msh")):
            print("未找到仿真数据，正在运行 demo_te101.py 生成...")
            demo_script = str(PROJECT_ROOT / "demo_te101.py")
            os.system(f'python "{demo_script}"')

    # 检查必需文件
    msh_path = os.path.join(run_dir, "mesh.msh")
    modes_path = os.path.join(run_dir, "modes.json")
    summary_path = os.path.join(run_dir, "post_summary.json")

    for path in [msh_path, modes_path, summary_path]:
        if not os.path.exists(path):
            print(f"错误: 找不到文件 {path}")
            print(f"请先运行仿真生成数据，或指定正确的 run_dir")
            return 1

    print(f"加载仿真数据: {run_dir}")

    # 加载数据
    nodes, tets = load_mesh_msh(msh_path)
    modes = load_modes(modes_path)
    post_modes = load_post_summary(summary_path)

    print(f"  网格: {len(nodes)} 节点, {len(tets)} 四面体")
    print(f"  模式: {len(modes)} 个")

    # 计算电场分布
    fields = compute_field_on_tets(modes, tets, nodes)

    # 构建交互图
    fig = build_interactive_figure(nodes, tets, modes, post_modes, fields)

    # 输出 HTML
    output_path = os.path.join(run_dir, "visualization.html")
    fig.write_html(output_path, include_plotlyjs="cdn", full_html=True)
    print(f"\n  ✓ 交互可视化已生成: {output_path}")
    print(f"    在浏览器中打开即可查看 3D 电场分布")

    # 尝试自动打开浏览器
    try:
        import webbrowser
        webbrowser.open(f"file:///{os.path.abspath(output_path).replace(os.sep, '/')}")
        print(f"    已自动在浏览器中打开")
    except Exception:
        pass

    return 0


if __name__ == "__main__":
    sys.exit(main())
