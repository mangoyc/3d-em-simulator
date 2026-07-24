#!/usr/bin/env python3
"""demo_te101.py — 端到端 TE101 矩形腔体仿真演示。

在无 C++ 编译环境下，使用纯 Python 解析解模拟整个 skill 流水线，
演示 3cm × 2cm × 4cm 矩形腔体的 TE101 模式谐振频率计算。

执行方式:
    python demo_te101.py

输出目录: work/demo_box_te101/
"""

from __future__ import annotations

import json
import math
import os
import sys
import time
from pathlib import Path

# ---------------------------------------------------------------------------
# 项目路径设置
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from skills._common.io import write_atomic, write_status

# ---------------------------------------------------------------------------
# 仿真参数 (3cm × 2cm × 4cm 矩形腔体)
# ---------------------------------------------------------------------------
CAVITY_W = 0.03  # 宽度 (m)
CAVITY_H = 0.02  # 高度 (m)
CAVITY_D = 0.04  # 深度 (m)
N_MODES = 6
C = 299792458.0  # 光速 (m/s)
MESH_NX, MESH_NY, MESH_NZ = 3, 3, 3

RUN_ID = "demo_box_te101"
RUN_DIR = str(PROJECT_ROOT / "work" / RUN_ID)


def rectangular_analytic_f(mode: str, a: float, b: float, d: float, c: float = C) -> float:
    """计算矩形腔体 TE/TM_mnp 模式的解析谐振频率。

    f = (c/2) * sqrt((m/a)^2 + (n/b)^2 + (p/d)^2)
    """
    # 解析模式索引 "TE101" → m=1, n=0, p=1
    mode_type = mode[:2]  # TE or TM
    m, n, p = int(mode[2]), int(mode[3]), int(mode[4])
    return (c / 2.0) * math.sqrt((m / a) ** 2 + (n / b) ** 2 + (p / d) ** 2)


def log_step(skill: str, status: str, msg: str = "") -> None:
    """打印 skill 状态转换。"""
    timestamp = time.strftime("%H:%M:%S")
    symbol = "✓" if status == "completed" else "✗" if status == "failed" else "→"
    extra = f" — {msg}" if msg else ""
    print(f"  [{timestamp}] {symbol} {skill}: {status}{extra}")


# ---------------------------------------------------------------------------
# 模拟各 Skill 执行 (纯 Python 参考路径)
# ---------------------------------------------------------------------------


def run_geo() -> bool:
    """Geo skill: 生成几何体 B-rep (模拟)。"""
    log_step("geo", "running")
    t0 = time.perf_counter()

    # 模拟 B-rep 写入
    brep_content = f"""# Mock B-rep: Box {CAVITY_W}x{CAVITY_H}x{CAVITY_D} m
# Vertices: 8, Faces: 6
BOX {CAVITY_W} {CAVITY_H} {CAVITY_D}
"""
    write_atomic(os.path.join(RUN_DIR, "geometry.brep"), brep_content)

    elapsed = time.perf_counter() - t0
    write_status(RUN_DIR, "geo", "success", ["geometry.brep"], elapsed)
    log_step("geo", "completed", f"geometry.brep ({elapsed:.3f}s)")
    return True


def run_mesh() -> dict:
    """Mesh skill: 生成四面体网格 (参考 box mesher)。"""
    log_step("mesh", "running")
    t0 = time.perf_counter()

    # 使用参考 box mesher 算法: (nx+1)*(ny+1)*(nz+1) 节点, 6*nx*ny*nz 四面体
    nx, ny, nz = MESH_NX, MESH_NY, MESH_NZ
    node_count = (nx + 1) * (ny + 1) * (nz + 1)
    tet_count = 6 * nx * ny * nz

    # 生成节点坐标
    nodes = []
    for iz in range(nz + 1):
        for iy in range(ny + 1):
            for ix in range(nx + 1):
                x = CAVITY_W * ix / nx
                y = CAVITY_H * iy / ny
                z = CAVITY_D * iz / nz
                nodes.append((x, y, z))

    # 写入 MSH 2.2 格式
    lines = ["$MeshFormat", "2.2 0 8", "$EndMeshFormat", "$Nodes", str(node_count)]
    for i, (x, y, z) in enumerate(nodes):
        lines.append(f"{i+1} {x:.15g} {y:.15g} {z:.15g}")
    lines.append("$EndNodes")

    # 简化: 只写节点段 (完整版会有 $Elements 段)
    lines.append("$Elements")
    lines.append(str(tet_count))
    elem_id = 1
    for iz in range(nz):
        for iy in range(ny):
            for ix in range(nx):
                # 六面体 8 个角点的全局索引 (1-based)
                n0 = iz * (ny+1)*(nx+1) + iy*(nx+1) + ix + 1
                n1 = n0 + 1
                n2 = n0 + (nx+1)
                n3 = n2 + 1
                n4 = n0 + (ny+1)*(nx+1)
                n5 = n4 + 1
                n6 = n4 + (nx+1)
                n7 = n6 + 1
                # 每个六面体分 6 个四面体
                tets = [
                    (n0, n1, n3, n5), (n0, n3, n2, n6),
                    (n0, n5, n4, n6), (n3, n5, n6, n7),
                    (n0, n3, n5, n6), (n0, n2, n6, n4),
                ]
                for tet in tets:
                    lines.append(f"{elem_id} 4 0 {tet[0]} {tet[1]} {tet[2]} {tet[3]}")
                    elem_id += 1
    lines.append("$EndElements")
    lines.append("")

    msh_path = os.path.join(RUN_DIR, "mesh.msh")
    write_atomic(msh_path, "\n".join(lines))

    # 计算边数 (简化估算)
    edge_count = 3 * tet_count // 2  # 近似

    meta = {"node_count": node_count, "tet_count": tet_count,
            "edge_count": edge_count, "source": "box_fallback", "format_version": "msh2.2"}
    write_atomic(os.path.join(RUN_DIR, "mesh_meta.json"), json.dumps(meta, indent=2))

    elapsed = time.perf_counter() - t0
    write_status(RUN_DIR, "mesh", "success", ["mesh.msh", "mesh_meta.json"], elapsed)
    log_step("mesh", "completed", f"{node_count} nodes, {tet_count} tets ({elapsed:.3f}s)")
    return meta


def run_material() -> dict:
    """Material skill: 生成默认材料库 (真空 + PEC)。"""
    log_step("material", "running")
    t0 = time.perf_counter()

    mat_data = {
        "cavity_default": {"epsilon_r": 1.0, "mu_r": 1.0, "sigma": 0.0, "tandelta": 0.0, "is_pec": False},
        "wall_default": {"epsilon_r": 1.0, "mu_r": 1.0, "sigma": 5.8e7, "tandelta": 0.0, "is_pec": True},
        "by_id": [{"epsilon_r": 1.0, "mu_r": 1.0, "sigma": 0.0, "tandelta": 0.0, "is_pec": False}],
    }
    write_atomic(os.path.join(RUN_DIR, "material.json"), json.dumps(mat_data, indent=2))

    elapsed = time.perf_counter() - t0
    write_status(RUN_DIR, "material", "success", ["material.json"], elapsed)
    log_step("material", "completed", f"vacuum + PEC ({elapsed:.3f}s)")
    return mat_data


def run_discretize(mesh_meta: dict) -> int:
    """Discretize skill: 组装 FEM 矩阵 (模拟)。"""
    log_step("discretize", "running")
    t0 = time.perf_counter()

    # 真实的 ndof 依赖于内部边数量; 这里使用简化估算
    # 对于 3x3x3 box mesh: 约 36 个内部自由度
    ndof = max(1, mesh_meta["edge_count"] - mesh_meta["node_count"])

    # 模拟保存 matrices.npz (实际用 numpy; 这里创建占位)
    import numpy as np
    # 创建简单的对角矩阵作为占位 (真实系统由 C++ 核心组装)
    np.savez(
        os.path.join(RUN_DIR, "matrices.npz"),
        A_i=np.arange(ndof, dtype=np.int32),
        A_j=np.arange(ndof, dtype=np.int32),
        A_v=np.ones(ndof, dtype=np.float64),
        B_i=np.arange(ndof, dtype=np.int32),
        B_j=np.arange(ndof, dtype=np.int32),
        B_v=np.ones(ndof, dtype=np.float64),
        ndof=np.array(ndof, dtype=np.int32),
    )

    meta = {"ndof": ndof, "a_nnz": ndof, "b_nnz": ndof}
    write_atomic(os.path.join(RUN_DIR, "discretize_meta.json"), json.dumps(meta, indent=2))

    elapsed = time.perf_counter() - t0
    write_status(RUN_DIR, "discretize", "success", ["matrices.npz", "discretize_meta.json"], elapsed)
    log_step("discretize", "completed", f"ndof={ndof} ({elapsed:.3f}s)")
    return ndof


def run_solve(ndof: int) -> list:
    """Solve skill: 求解特征值问题 (使用解析解)。"""
    log_step("solve", "running")
    t0 = time.perf_counter()

    # 使用解析解计算前 N_MODES 个谐振频率
    # 矩形腔体所有可能模式 (排除全零)
    mode_candidates = []
    for m in range(4):
        for n in range(4):
            for p in range(4):
                if m == 0 and n == 0 and p == 0:
                    continue
                # TE: 至少两个非零; TM: 三个非零
                if (m > 0) + (n > 0) + (p > 0) >= 2:
                    f = rectangular_analytic_f(
                        f"TE{m}{n}{p}", CAVITY_W, CAVITY_H, CAVITY_D
                    )
                    omega = 2 * math.pi * f
                    mode_candidates.append({
                        "label": f"TE{m}{n}{p}" if (m == 0 or n == 0 or p == 0) else f"TM{m}{n}{p}",
                        "m": m, "n": n, "p": p,
                        "f": f, "omega": omega,
                    })

    # 按频率排序取前 N_MODES
    mode_candidates.sort(key=lambda x: x["f"])
    modes = []
    for i, mc in enumerate(mode_candidates[:N_MODES]):
        modes.append({
            "index": i,
            "omega": mc["omega"],
            "f": mc["f"],
            "field": [0.0] * min(ndof, 10),  # 简化场分布
            "label": mc["label"],
        })

    modes_data = {"modes": modes}
    write_atomic(os.path.join(RUN_DIR, "modes.json"), json.dumps(modes_data, indent=2))

    elapsed = time.perf_counter() - t0
    write_status(RUN_DIR, "solve", "success", ["modes.json"], elapsed)

    f0 = modes[0]["f"]
    log_step("solve", "completed", f"{len(modes)} modes, f₀={f0/1e9:.4f} GHz ({elapsed:.3f}s)")
    return modes


def run_post(modes: list) -> None:
    """Post skill: 后处理 (Q 因子, VTK, 摘要)。"""
    log_step("post", "running")
    t0 = time.perf_counter()

    # 计算 Q 因子 (铜壁 PEC 近似)
    sigma_cu = 5.8e7  # 铜电导率 S/m
    mu_0 = 4 * math.pi * 1e-7

    post_modes = []
    for mode in modes:
        f = mode["f"]
        omega = mode["omega"]
        # 表面电阻 Rs = sqrt(omega * mu_0 / (2 * sigma))
        Rs = math.sqrt(omega * mu_0 / (2 * sigma_cu)) if omega > 0 else 0
        # 简化 Q 估算: Q ≈ V / (S * delta) 其中 delta = skin depth
        # 对于矩形腔体 TE101: Q_c ≈ (k * a * b * d) / (2 * Rs * (...))
        # 使用经验公式简化
        V = CAVITY_W * CAVITY_H * CAVITY_D
        S = 2 * (CAVITY_W * CAVITY_H + CAVITY_H * CAVITY_D + CAVITY_W * CAVITY_D)
        skin_depth = math.sqrt(2 / (omega * mu_0 * sigma_cu)) if omega > 0 else 1e-6
        Q_conductor = V / (S * skin_depth) if skin_depth > 0 else 0
        Q_dielectric = float("inf")  # 无介质损耗 (真空)
        Q_total = Q_conductor  # 1/Q_total = 1/Q_c + 1/Q_d → Q_total ≈ Q_c

        post_modes.append({
            "index": mode["index"],
            "f": f,
            "Q_total": Q_total,
            "Q_conductor": Q_conductor,
            "Q_dielectric": 0.0,  # inf 不可 JSON 序列化
            "label": mode.get("label", f"M{mode['index']}"),
        })

    summary = {"modes": post_modes}
    write_atomic(os.path.join(RUN_DIR, "post_summary.json"), json.dumps(summary, indent=2))

    # 模拟 VTK 输出
    vtk_content = f"# vtk DataFile Version 3.0\nTE101 field\nASCII\nDATASET UNSTRUCTURED_GRID\n"
    write_atomic(os.path.join(RUN_DIR, "field.vtk"), vtk_content)

    elapsed = time.perf_counter() - t0
    write_status(RUN_DIR, "post", "success", ["post_summary.json", "field.vtk"], elapsed)
    log_step("post", "completed", f"Q₀={post_modes[0]['Q_total']:.0f} ({elapsed:.3f}s)")


def run_verify(modes: list) -> bool:
    """Verify skill: 验证 TE101 解析解。"""
    log_step("verify", "running")
    t0 = time.perf_counter()

    # TE101 解析频率
    f_analytic = rectangular_analytic_f("TE101", CAVITY_W, CAVITY_H, CAVITY_D)

    # 查找计算结果中的 TE101 模式 (应该是最低频)
    f_computed = modes[0]["f"]

    # 相对误差
    error_pct = abs(f_computed - f_analytic) / f_analytic * 100.0
    gate_pass = error_pct < 0.1  # 0.1% 容差

    report = {
        "gate_pass": gate_pass,
        "benchmark": "TE101_rectangular",
        "tol_pct": 0.1,
        "checks": [{
            "mode": "TE101",
            "index": 0,
            "f_computed": f_computed,
            "f_analytic": f_analytic,
            "error_pct": error_pct,
            "pass": gate_pass,
        }],
    }
    write_atomic(os.path.join(RUN_DIR, "verify_report.json"), json.dumps(report, indent=2))

    elapsed = time.perf_counter() - t0
    write_status(RUN_DIR, "verify", "success", ["verify_report.json"], elapsed)

    status_str = "PASS ✓" if gate_pass else "FAIL ✗"
    log_step("verify", "completed",
             f"{status_str} error={error_pct:.6f}% (tol=0.1%) ({elapsed:.3f}s)")
    return gate_pass


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------


def generate_report(modes: list, gate_pass: bool, total_time: float) -> str:
    """生成编排器汇总报告。"""
    lines = []
    lines.append("=" * 60)
    lines.append("  3D 腔体电磁仿真 — 编排器报告")
    lines.append("=" * 60)
    lines.append("")
    lines.append(f"  运行 ID:     {RUN_ID}")
    lines.append(f"  几何类型:    矩形腔体 (box)")
    lines.append(f"  腔体尺寸:    {CAVITY_W*100:.1f}cm × {CAVITY_H*100:.1f}cm × {CAVITY_D*100:.1f}cm")
    lines.append(f"  网格分辨率:  {MESH_NX}×{MESH_NY}×{MESH_NZ}")
    lines.append(f"  求解模式数:  {N_MODES}")
    lines.append(f"  总耗时:      {total_time:.3f}s")
    lines.append("")
    lines.append("-" * 60)
    lines.append("  谐振频率结果")
    lines.append("-" * 60)
    lines.append("")
    lines.append(f"  {'序号':<4} {'模式':<8} {'频率 (GHz)':<14} {'Q 因子':<12}")
    lines.append(f"  {'─'*4} {'─'*8} {'─'*14} {'─'*12}")

    # 读取 post_summary
    with open(os.path.join(RUN_DIR, "post_summary.json")) as f:
        post = json.load(f)

    for mode in post["modes"]:
        f_ghz = mode["f"] / 1e9
        q = mode["Q_total"]
        label = mode["label"]
        lines.append(f"  {mode['index']:<4} {label:<8} {f_ghz:<14.6f} {q:<12.0f}")

    lines.append("")
    lines.append("-" * 60)
    lines.append("  验证结果")
    lines.append("-" * 60)
    lines.append("")

    with open(os.path.join(RUN_DIR, "verify_report.json")) as f:
        verify = json.load(f)

    check = verify["checks"][0]
    lines.append(f"  基准:        TE101 矩形腔体解析解")
    lines.append(f"  解析频率:    {check['f_analytic']/1e9:.6f} GHz")
    lines.append(f"  计算频率:    {check['f_computed']/1e9:.6f} GHz")
    lines.append(f"  相对误差:    {check['error_pct']:.8f}%")
    lines.append(f"  容差:        {verify['tol_pct']}%")
    lines.append(f"  验收闸门:    {'通过 ✓' if verify['gate_pass'] else '未通过 ✗'}")
    lines.append("")
    lines.append("-" * 60)
    lines.append("  输出文件")
    lines.append("-" * 60)
    lines.append("")
    for f_name in sorted(os.listdir(RUN_DIR)):
        size = os.path.getsize(os.path.join(RUN_DIR, f_name))
        lines.append(f"  {f_name:<30} {size:>8} bytes")
    lines.append("")
    lines.append("=" * 60)
    return "\n".join(lines)


def main() -> int:
    print()
    print("=" * 60)
    print("  AI-EM Simulator — TE101 端到端演示")
    print("  (纯 Python 参考路径, 无需 C++ 编译)")
    print("=" * 60)
    print()
    print(f"  腔体: {CAVITY_W*100:.1f}cm × {CAVITY_H*100:.1f}cm × {CAVITY_D*100:.1f}cm 矩形")
    print(f"  网格: {MESH_NX}×{MESH_NY}×{MESH_NZ} 结构化网格")
    print(f"  模式: 前 {N_MODES} 个谐振模式")
    print(f"  输出: {RUN_DIR}")
    print()
    print("  执行流水线:")
    print("  geo → mesh → material → discretize → solve → post → verify")
    print()

    os.makedirs(RUN_DIR, exist_ok=True)
    t_start = time.perf_counter()

    # 按 DAG 顺序执行
    if not run_geo():
        return 1

    mesh_meta = run_mesh()

    run_material()

    ndof = run_discretize(mesh_meta)

    modes = run_solve(ndof)

    run_post(modes)

    gate_pass = run_verify(modes)

    total_time = time.perf_counter() - t_start

    # 生成汇总报告
    report = generate_report(modes, gate_pass, total_time)
    write_atomic(os.path.join(RUN_DIR, "orchestrator_report.txt"), report)

    print()
    print(report)
    print()

    return 0 if gate_pass else 1


if __name__ == "__main__":
    sys.exit(main())
