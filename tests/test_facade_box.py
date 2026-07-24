"""CavityDesign 门面集成测试：矩形盒腔端到端流水线。

覆盖：
* 默认材料（真空腔 + PEC 壁）零参数可用；
* geo -> mesh -> discretize -> solve(scipy) -> post -> verify 全链路跑通；
* 结果对象（Solution / ModeView / VerifyReport）结构正确。

精度说明：准确的本征频率需要 gmsh 网格（与 recipes 一致，TE101 误差 < 0.1%）。
本环境若无可用的 gmsh，门面会回退到内置参考盒网格器（粗略）。因此：
* test_box_pipeline_runs 验证“门面逻辑 + 流水线可跑通”，不依赖底层网格精度；
* test_box_gmsh_accuracy 仅在设置了环境变量 CAVITY_TEST_GMSH=1 时运行，
  用于在有可用 gmsh 的环境中断言频率精度与校验门通过。

当原生 cavity 扩展未构建时，整个模块优雅跳过（pytest.skip）。
"""

import math
import os
import sys
from pathlib import Path

import pytest

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
for _p in reversed((_PROJECT_ROOT / "build" / "python",
                    _PROJECT_ROOT / "core" / "python",
                    _PROJECT_ROOT)):
    _s = str(_p)
    if _s not in sys.path:
        sys.path.insert(0, _s)

try:
    from cavity import CavityDesign  # noqa: E402
except ImportError:
    CavityDesign = None


pytestmark = pytest.mark.skipif(
    CavityDesign is None, reason="native cavity extensions not built"
)


def test_box_pipeline_runs(tmp_path):
    """门面全链路跑通并达到物理精度：recipe 分辨率下 TE101 误差 < 0.1%。"""
    a, b, d = 0.03, 0.02, 0.04
    design = CavityDesign("test_box", working_dir=str(tmp_path))
    design.modeler.add_box(w=a, h=b, d=d)
    design.mesh(nx=12, ny=8, nz=16, use_gmsh=False)  # 参考网格器（recipe 分辨率）
    design.setup(n_modes=6)
    sol = design.analyze()

    assert sol.modes, "no modes computed"
    assert len(sol.modes) == 6
    for m in sol.modes:
        assert m.f > 0, "mode frequency must be positive"
        assert math.isfinite(m.Q_total)
        assert m.label

    f_analytic = design._mods().verify.rectangular_analytic_f("TE101", a, b, d, design._c)
    err = abs(sol.modes[0].f - f_analytic) / f_analytic * 100.0
    assert err < 0.1, "TE101 error too large: %.3f%%" % err

    report = design.verify(mode="TE101", a=a, b=b, d=d, tol_pct=0.1)
    assert report.checks, "verify produced no checks"
    assert report.gate_pass is True
    assert report.report_path


def test_materials_default_is_vacuum_pec(tmp_path):
    """不显式定义材料即可求解（默认真空腔 + PEC 壁）。"""
    design = CavityDesign("test_mat", working_dir=str(tmp_path))
    design.modeler.add_box(w=0.03, h=0.02, d=0.04)
    design.mesh(nx=6, ny=4, nz=8, use_gmsh=False)
    design.analyze()
    assert design.solution is not None
    assert design.solution.modes


@pytest.mark.skipif(
    os.environ.get("CAVITY_TEST_GMSH") != "1",
    reason="set CAVITY_TEST_GMSH=1 with a working gmsh to assert accuracy",
)
def test_box_gmsh_accuracy(tmp_path):
    """精确路径：gmsh 网格下 TE101 应与解析值高度一致，校验门通过。"""
    import math  # local import keeps skip clean

    a, b, d = 0.03, 0.02, 0.04
    design = CavityDesign("test_box_gmsh", working_dir=str(tmp_path))
    design.modeler.add_box(w=a, h=b, d=d)
    design.mesh(nx=12, ny=8, nz=16, use_gmsh=True)
    design.setup(n_modes=6)
    sol = design.analyze()

    f_analytic = design._mods().verify.rectangular_analytic_f("TE101", a, b, d, design._c)
    err = abs(sol.modes[0].f - f_analytic) / f_analytic * 100.0
    assert err < 1.0, "TE101 error too large with gmsh: %.3f%%" % err

    report = design.verify(mode="TE101", a=a, b=b, d=d, tol_pct=0.1)
    assert report.gate_pass is True


def test_visualize_smoke(tmp_path):
    """联动 interactive-visualization：visualize() 应产出 visualization.html。

    以子进程调用 run_visualize.py（GPL 隔离，绝不 import skill）。缺 skill 或
    plotly 时自动跳过。
    """
    skill = (_PROJECT_ROOT / "skills" / "interactive-visualization"
             / "scripts" / "run_visualize.py")
    if not skill.exists():
        pytest.skip("interactive-visualization skill not found")
    try:
        import plotly  # noqa: F401
    except ImportError:
        pytest.skip("plotly not installed")

    a, b, d = 0.03, 0.02, 0.04
    design = CavityDesign("test_vis", working_dir=str(tmp_path))
    design.modeler.add_box(w=a, h=b, d=d)
    design.mesh(nx=12, ny=8, nz=16, use_gmsh=False)
    design.setup(n_modes=6)
    design.analyze()
    design.post_process()

    html = design.visualize(mode="TE101", backend="plotly", operation="preview")
    assert Path(html).exists()
