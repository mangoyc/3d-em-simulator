#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""interactive_cavity.py — 最简 3D 腔体谐振仿真（可交互）。

使用项目真实的 cavity 绑定 (Nédélec 棱边元) 完成端到端:
    mesh_parse(参考 box 网格) -> discretize(组装 A,B) -> solve(求正特征值)

支持终端交互式输入腔体尺寸 / 网格分辨率 / 模式数量。

用法:
    python interactive_cavity.py                       # 交互
    python interactive_cavity.py --w 0.03 --h 0.02 --d 0.04 --nx 12 --ny 8 --nz 16 --n 6
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "build" / "python"))

import cavity.mesh_parse as mp
import cavity.discretize as dc
import cavity.solve as sv
import cavity.material as mat

C = 299792458.0


def analytic_te(w, h, d, mode="TE101"):
    m, n, s = int(mode[2]), int(mode[3]), int(mode[4])
    return (C / 2.0) * ((m / w) ** 2 + (n / h) ** 2 + (s / d) ** 2) ** 0.5


def run(w, h, d, nx, ny, nz, n_modes):
    # 1) 参考 box 网格
    spec = mp.BoxMeshSpec(w, h, d, nx, ny, nz)
    mesh = mp.generate_box_mesh(spec)

    # 2) 材料 (真空 + PEC 腔壁)
    mats = mat.MaterialLibrary()

    # 3) 离散化: 组装 A(curl-curl) / B(mass)
    di = dc.DiscretizeInput()
    di.mesh = mesh
    di.materials = mats
    di.pec_walls = True
    res = dc.Discretizer().assemble(di)
    if res.empty():
        raise RuntimeError(f"discretize failed: {res.error}")

    # 4) 求解 (参考逆迭代; 自动取最小正特征值)
    si = sv.SolveInput()
    si.A = res.A
    si.B = res.B
    si.ndof = res.ndof
    si.n_modes = n_modes
    si.c = C
    sol = sv.solve(si)
    if not sol.ok:
        raise RuntimeError(f"solve failed: {sol.error}")
    return mesh, res, sol


def main():
    ap = argparse.ArgumentParser(description="最简 3D 腔体谐振仿真 (可交互)")
    ap.add_argument("--w", type=float, default=0.03)
    ap.add_argument("--h", type=float, default=0.02)
    ap.add_argument("--d", type=float, default=0.04)
    ap.add_argument("--nx", type=int, default=12)
    ap.add_argument("--ny", type=int, default=8)
    ap.add_argument("--nz", type=int, default=16)
    ap.add_argument("--n", type=int, default=6)
    args = ap.parse_args()

    # 交互
    if sys.stdin.isatty():
        try:
            q = input(f"腔体尺寸(米) [默认 {args.w}x{args.h}x{args.d}]: ").strip()
            if q:
                p = q.replace("x", " ").replace(",", " ").split()
                if len(p) >= 3:
                    args.w, args.h, args.d = map(float, p[:3])
            q = input(f"网格分辨率 nx,ny,nz [默认 {args.nx},{args.ny},{args.nz}]: ").strip()
            if q:
                p = q.replace("x", " ").replace(",", " ").split()
                if len(p) >= 3:
                    args.nx, args.ny, args.nz = map(int, p[:3])
            q = input(f"求解模式数 [默认 {args.n}]: ").strip()
            if q:
                args.n = int(q)
        except (EOFError, KeyboardInterrupt):
            pass

    w, h, d = args.w, args.h, args.d
    print(f"\n=== 矩形腔体仿真: {w*100:.1f}cm x {h*100:.1f}cm x {d*100:.1f}cm ===")
    print(f"网格: {args.nx}x{args.ny}x{args.nz}  | 模式数: {args.n}")

    mesh, res, sol = run(w, h, d, args.nx, args.ny, args.nz, args.n)
    print(f"自由度 ndof = {res.ndof} (棱边元)")

    analytic_te101 = analytic_te(w, h, d, "TE101")
    print(f"\n{'#':>3} {'f(Hz)':>16} {'f(GHz)':>10} {'相对误差':>10}")
    rows = []
    for mode in sol.modes:
        f = mode.f
        rel = (f - analytic_te101) / analytic_te101 * 100 if f else float('nan')
        rows.append({"index": mode.index, "f": f, "omega": mode.omega})
        flag = "  <- TE101" if abs(rel) < 5 else ""
        print(f"{mode.index:>3} {f:>16.3f} {f/1e9:>10.4f} {rel:>9.3f}%{flag}")

    # 验收
    f0 = sol.modes[0].f if sol.modes else 0.0
    err0 = abs(f0 - analytic_te101) / analytic_te101 * 100 if f0 else float('nan')
    gate = "PASS" if err0 < 0.1 else ("WARN" if err0 < 5 else "FAIL")
    print(f"\nTE101 解析基准 = {analytic_te101:.3f} Hz, 最小正模误差 = {err0:.3f}%  -> GATE={gate}")

    out = ROOT / "work" / "interactive"
    out.mkdir(parents=True, exist_ok=True)
    (out / "modes.json").write_text(json.dumps({
        "geometry": {"w": w, "h": h, "d": d},
        "mesh": {"nx": args.nx, "ny": args.ny, "nz": args.nz, "ndof": res.ndof},
        "analytic_te101_Hz": analytic_te101,
        "te101_error_pct": err0,
        "gate": gate,
        "modes": rows,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"结果已保存: {out / 'modes.json'}")


if __name__ == "__main__":
    main()
