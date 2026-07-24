"""CavityDesign 快速上手示例（对标 PyAEDT 的 Hfss 体验）。

矩形金属腔 TE101 端到端：建模 -> 材料 -> 网格 -> 求解 -> 后处理 -> 校验。
可直接运行：

    python examples/cavity_design_quickstart.py

（必要时把 core/python 与 build/python 加入 PYTHONPATH 以导入已编译的 cavity 包。）

说明：
* 网格默认用内置参考盒网格器（在 recipe 分辨率下 TE101 误差 < 0.1%）。
  若环境有 gmsh，可改用 design.mesh(nx, ny, nz, use_gmsh=True) 获得更高精度
  （亦支持 STEP/IGES 导入几何，必须用 gmsh）。
* core 的几何构建器用 C++ fstream 写文件，当前不支持非 ASCII 路径，因此这里
  用 ASCII 临时目录作为工作目录（与 skills 层一致的约束）。
"""

import math
import sys
import tempfile
from pathlib import Path

# 让示例在仓库内直接运行时也能找到 cavity 包。
# 原生 pybind11 扩展（cavity.geo 等 .pyd）在 build/python 下，纯 Python 源
# （含本门面）在 core/python 下，两者都需加入路径，且 build 优先。
_PROJECT_ROOT = Path(__file__).resolve().parents[1]
for _p in reversed((_PROJECT_ROOT / "build" / "python",
                    _PROJECT_ROOT / "core" / "python",
                    _PROJECT_ROOT)):
    _s = str(_p)
    if _s not in sys.path:
        sys.path.insert(0, _s)

from cavity import CavityDesign  # noqa: E402


def main() -> int:
    # 物理尺寸（米）：a=宽, b=高, d=深 —— 与矩形腔解析公式一致。
    a, b, d = 0.03, 0.02, 0.04

    # ASCII 临时工作目录（core 几何构建器当前不支持非 ASCII 路径）。
    workdir = tempfile.mkdtemp(prefix="cavity_")
    design = CavityDesign("rect_te101", working_dir=workdir)
    design.modeler.add_box(w=a, h=b, d=d)          # 真空腔 + PEC 壁（默认）
    design.mesh(nx=12, ny=8, nz=16, use_gmsh=False)  # 参考盒网格器（recipe 分辨率，已足够精确）
    design.setup(n_modes=6)
    sol = design.analyze()

    print("=== Resonant modes ===")
    for m in sol.modes:
        print("  %s  f=%.4f GHz  Q_total=%.3e" % (m.label, m.f / 1e9, m.Q_total))

    f_analytic = design._mods().verify.rectangular_analytic_f("TE101", a, b, d, design._c)
    err = abs(sol.modes[0].f - f_analytic) / f_analytic * 100.0
    print("\nAnalytic TE101 = %.4f GHz" % (f_analytic / 1e9))
    print("Computed  TE101 = %.4f GHz" % (sol.modes[0].f / 1e9))
    print("Relative error = %.3f %%" % err)

    report = design.verify(mode="TE101", a=a, b=b, d=d, tol_pct=0.1)
    print("\n=== Verification ===")
    for c in report.checks:
        print("  %s" % c)
    print("gate_pass =", report.gate_pass)

    # 门面逻辑 + 物理精度校验。
    assert sol.modes, "no modes computed"
    assert err < 0.1, "TE101 error too large: %.3f%%" % err
    assert report.gate_pass, "verification gate did not pass"
    print("\nOK: CavityDesign quickstart passed (TE101 error %.3f%%)." % err)
    return 0


if __name__ == "__main__":
    sys.exit(main())
