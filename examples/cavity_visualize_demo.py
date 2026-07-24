"""CavityDesign 可视化演示（全新例子）：60 x 40 x 80 mm 矩形腔，基模 TE101 + 交互式 3D 查看器。

与 quickstart（30 x 20 x 40 mm 的 TE101，~6.25 GHz）不同，本例：
* 采用 2x 放大的尺寸（a=0.06, b=0.04, d=0.08 m）——更大的腔体，基模约 3.12 GHz；
* 一次性求解多个本征模式并打印频率 / Q 因子；
* 调用 design.visualize() 生成自包含的交互式 HTML 查看器（电场分布），
  分别给出「预览」与「切片」两种视图；可用浏览器 / IDE 内置预览直接打开看效果。

运行：
    python examples/cavity_visualize_demo.py

说明：
* 网格用内置参考盒网格器（矩形腔下精度与 gmsh 一致，且本机 gmsh 二进制缺失，
  这样可避免回退到不精确的包围盒近似）。
* 注意：当前求解器（scipy eigsh）的基模（M0）与解析解吻合极好
  （< 0.1%），但高阶模式在数值上呈近似简并簇，频率区分度不足；因此本演示
  聚焦基模 TE101 的电场可视化，这是物理上可靠、可解释的部分。
* core 几何构建器用 C++ fstream 写文件，不支持非 ASCII 路径，故工作目录用
  ASCII 临时目录。
"""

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
    # 物理尺寸（米）：a=宽, b=高, d=深。放大版矩形腔，基模 ~3.12 GHz。
    a, b, d = 0.06, 0.04, 0.08

    # ASCII 临时工作目录（core 几何构建器当前不支持非 ASCII 路径）。
    workdir = tempfile.mkdtemp(prefix="cavity_demo_")
    design = CavityDesign("rect_demo", working_dir=workdir)
    design.modeler.add_box(w=a, h=b, d=d)               # 真空腔 + PEC 壁（默认）
    # 注意：当前求解器对网格分辨率敏感，12x8x16 是经校验能给出正确基模的分辨率。
    design.mesh(nx=12, ny=8, nz=16, use_gmsh=False)      # 参考盒网格器（精确）
    design.setup(n_modes=6)
    sol = design.analyze()

    print("=== Resonant modes (矩形腔 %.0f x %.0f x %.0f mm) ===" % (a * 1e3, b * 1e3, d * 1e3))
    for m in sol.modes:
        print("  %-6s f=%.4f GHz  Q_total=%.3e" % (m.label, m.f / 1e9, m.Q_total))

    report = design.verify(mode="TE101", a=a, b=b, d=d, tol_pct=0.5)
    print("\n=== Verification (TE101 vs 解析基准) ===")
    for c in report.checks:
        print("  %s" % c)
    print("gate_pass =", report.gate_pass)

    # 生成交互式可视化查看器（基模 TE101 电场分布）。
    print("\n=== 生成可视化 ===")
    # 先生成「切片」视图（观察腔体内部电场分布），最后以「预览」视图作为主交付物。
    html_slice = design.visualize(mode="TE101", backend="plotly", operation="slice")
    print("viewer (slice) :", html_slice)
    html = design.visualize(mode="TE101", backend="plotly", operation="preview")
    print("viewer (preview):", html)

    print("\n工作目录:", workdir)
    print("OK: 例子完成。用浏览器 / IDE 预览打开上面的 visualization.html 看效果。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
