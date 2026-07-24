"""cavity.facade - 高层 CavityDesign 门面（对标 PyAEDT 上手体验）。

把 core 的七个 pybind11 子模块（geo / mesh_parse / material / discretize /
solve / post / verify）收敛为一个面向对象、链式可调的门面。用户只需几行
Python 即可完成：几何建模 -> 材料定义 -> 网格划分 -> 离散化 -> 求解 ->
后处理（Q 因子 + VTK）-> 解析基准校验，无需手写 JSON 契约、调用 run_*.py
或管理 .brep/.msh/.npz 中间文件。

快速上手（矩形腔 TE101）::

    from cavity import CavityDesign

    design = CavityDesign("my_cavity")
    design.modeler.add_box(w=0.03, h=0.02, d=0.04)   # 真空腔 + PEC 壁（默认）
    design.mesh(nx=8, ny=6, nz=12)
    design.setup(n_modes=6)
    design.analyze()

    for m in design.solution.modes:
        print(m.index, m.f, m.Q_total)

    report = design.verify(mode="TE101", a=0.03, b=0.02, d=0.04, tol_pct=0.1)
    print("gate_pass:", report.gate_pass)

设计要点：
* 原生 pybind11 子模块在首次使用时才导入（惰性），因此即使内核未编译，
  ``import cavity`` 仍可成功；只有在真正构造/使用 CavityDesign 时才会在 2
  秒内给出清晰的安装/构建指引。
* 网格步骤保持 GPL 隔离：仅通过 ``subprocess`` 调用 gmsh CLI，绝不
  ``import gmsh``；.msh 解析一律走 ``cavity.mesh_parse.MeshParser.parse``。
* 求解稳健性：复刻 run_solve 的回退策略——小网格（free dof <= 1500）优先用
  C++ 密集/参考求解器，大网格或失败时回退到 scipy ARPACK (eigsh)。
"""

from __future__ import annotations

import json
import logging
import math
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import List, Optional

__all__ = ["CavityDesign", "CavityDesignError", "ModeView", "Solution", "VerifyReport"]

_log = logging.getLogger("cavity.facade")

# gmsh 子进程超时（秒），与 skills/mesh 保持一致（GPL 隔离 + NFR4）。
_GMSH_TIMEOUT = 60


class CavityDesignError(RuntimeError):
    """门面层统一异常；所有用户可见的错误都通过它抛出，并附安装/构建指引。"""


class ModeView:
    """求解模式（特征值）的轻量只读视图，便于打印与遍历。

    合并了求解结果（频率/角频率/场）与后处理结果（Q 因子）。
    """

    __slots__ = ("index", "f", "omega", "field",
                 "Q_total", "Q_conductor", "Q_dielectric", "label")

    def __init__(self, mode, report):
        self.index = mode.index
        self.f = mode.f
        self.omega = mode.omega
        self.field = list(mode.field)
        if report is not None:
            self.Q_total = report.Q_total
            self.Q_conductor = report.Q_conductor
            self.Q_dielectric = report.Q_dielectric
            self.label = report.label
        else:
            self.Q_total = float("nan")
            self.Q_conductor = float("nan")
            self.Q_dielectric = float("nan")
            self.label = "M%d" % mode.index

    def __repr__(self) -> str:
        return ("Mode(index=%d, f=%.4e Hz, Q_total=%.3e, label=%s)"
                % (self.index, self.f, self.Q_total, self.label))


class Solution:
    """analyze()/post_process() 的结果容器。

    通过 ``.modes`` 访问每个模式的频率与 Q 因子；通过 ``.vtk_path`` /
    ``.summary_path`` 访问后处理导出文件。
    """

    def __init__(self, solve_res, post_res):
        self._solve = solve_res
        self._post = post_res
        reports = {r.index: r for r in post_res.modes}
        self.modes: List[ModeView] = [
            ModeView(m, reports.get(m.index)) for m in solve_res.modes
        ]

    @property
    def vtk_path(self) -> str:
        return self._post.vtk_path

    @property
    def summary_path(self) -> str:
        return self._post.json_path

    @property
    def report(self):
        return self._post

    def __repr__(self) -> str:
        return "Solution(modes=%d, vtk=%s)" % (len(self.modes), self._post.vtk_path)


class CheckView:
    """verify() 单模式比对结果；注意原始字段 ``pass`` 在 Python 中暴露为
    ``pass_``（pass 是保留字）。"""

    __slots__ = ("index", "f_computed", "f_analytic", "error_pct", "pass_")

    def __init__(self, check):
        self.index = check.index
        self.f_computed = check.f_computed
        self.f_analytic = check.f_analytic
        self.error_pct = check.error_pct
        self.pass_ = check.pass_

    def __repr__(self) -> str:
        return ("Check(index=%d, f_computed=%.4e, f_analytic=%.4e, "
                "error_pct=%.3f, pass=%s)"
                % (self.index, self.f_computed, self.f_analytic,
                   self.error_pct, self.pass_))


class VerifyReport:
    """verify() 的解析基准校验报告。"""

    def __init__(self, result):
        self.ok = result.ok
        self.gate_pass = result.gate_pass
        self.report_path = result.report_path
        self.error = result.error
        self.checks: List[CheckView] = [CheckView(c) for c in result.checks]

    def __repr__(self) -> str:
        return "VerifyReport(gate_pass=%s, checks=%d)" % (self.gate_pass, len(self.checks))


class Modeler:
    """几何建模子对象，对标 PyAEDT 的 ``hfss.modeler``。"""

    def __init__(self, design: "CavityDesign"):
        self._d = design

    def add_box(self, w: float, h: float, d: float, center: bool = True) -> "CavityDesign":
        """添加一个长方体腔体（米）。几何居中于原点（位置不影响本征频率）。"""
        mods = self._d._mods()
        spec = mods.geo.GeometrySpec()
        spec.kind = mods.geo.GeometryKind.Box
        spec.box = mods.geo.BoxSpec(w, h, d)
        res = mods.geo.GeometryBuilder.build(spec, str(self._d._workdir), self._d.project)
        if not res.ok:
            raise CavityDesignError("Geometry build failed: %s" % res.error)
        self._d._geo_result = res
        self._d._geo_kind = "Box"
        self._d._geo_dims = (w, h, d)
        return self._d

    def add_cylinder(self, radius: float, height: float, axis: str = "z") -> "CavityDesign":
        """添加一个圆柱腔体（半径/高度，米，axis=z）。"""
        if axis.lower() != "z":
            raise CavityDesignError("Only axis='z' cylinders are supported by the builder.")
        mods = self._d._mods()
        spec = mods.geo.GeometrySpec()
        spec.kind = mods.geo.GeometryKind.Cylinder
        spec.cylinder = mods.geo.CylinderSpec(radius, height)
        res = mods.geo.GeometryBuilder.build(spec, str(self._d._workdir), self._d.project)
        if not res.ok:
            raise CavityDesignError("Geometry build failed: %s" % res.error)
        self._d._geo_result = res
        self._d._geo_kind = "Cylinder"
        # 回退网格用包围盒尺寸（直径 x 直径 x 高）。
        self._d._geo_dims = (2.0 * radius, 2.0 * radius, height)
        return self._d

    def import_step(self, path: str) -> "CavityDesign":
        """从 STEP/IGES 文件导入几何；后续网格走 gmsh 子进程（失败回退包围盒）。"""
        mods = self._d._mods()
        p = Path(path)
        if not p.exists():
            raise CavityDesignError("STEP file not found: %s" % path)
        res = mods.geo.GeometryBuilder.import_step(str(p), str(self._d._workdir), self._d.project)
        if not res.ok:
            raise CavityDesignError("STEP import failed: %s" % res.error)
        self._d._geo_result = res
        self._d._geo_kind = "Step"
        bb = res.bbox
        self._d._geo_dims = (bb.width(), bb.height(), bb.depth())
        return self._d


class Materials:
    """材料库子对象；默认即为真空腔体 + PEC 金属壁，零参数即可用。"""

    def _ensure(self):
        if self._d._materials is None:
            mods = self._d._mods()
            self._d._materials = mods.material.MaterialBuilder.make_default_library()
        return self._d._materials

    def __init__(self, design: "CavityDesign"):
        self._d = design

    def assign_vacuum_cavity(self) -> "CavityDesign":
        mods = self._d._mods()
        lib = self._ensure()
        vac = mods.material.Material()
        vac.epsilon_r = 1.0
        vac.mu_r = 1.0
        vac.sigma = 0.0
        vac.tandelta = 0.0
        vac.is_pec = False
        lib.cavity_default = vac
        return self._d

    def assign_pec_walls(self) -> "CavityDesign":
        mods = self._d._mods()
        lib = self._ensure()
        pec = mods.material.Material()
        pec.is_pec = True
        pec.epsilon_r = 1.0
        pec.mu_r = 1.0
        pec.sigma = 5.8e7
        pec.tandelta = 0.0
        lib.wall_default = pec
        return self._d

    def assign(self, region: int = 0, epsilon_r: float = 1.0, mu_r: float = 1.0,
               sigma: float = 0.0, tandelta: float = 0.0,
               is_pec: bool = False) -> "CavityDesign":
        """为某个区域（默认 0=整个腔体）显式指定材料参数。"""
        mods = self._d._mods()
        lib = self._ensure()
        mat = mods.material.Material()
        mat.epsilon_r = epsilon_r
        mat.mu_r = mu_r
        mat.sigma = sigma
        mat.tandelta = tandelta
        mat.is_pec = is_pec
        lib.by_id[region] = mat
        return self._d


class CavityDesign:
    """高层门面：把七阶段流水线收敛为几行链式调用。

    所有中间产物（.brep/mesh.msh/material.json/matrices.npz/modes.json/
    post_summary.json/field.vtk/verify_report.json）都落在 ``working_dir``，
    用户无需感知。链式方法（modeler.*/materials.*/mesh/setup）返回 ``self``，
    支持一行串到底；``analyze()`` 返回 ``Solution`` 以便立即取结果。
    """

    def __init__(self, project: str = "cavity", working_dir: Optional[str] = None):
        self.project = project
        if working_dir is None:
            self._workdir = Path.cwd() / ("%s_cavity" % project)
        else:
            self._workdir = Path(working_dir)
        self._workdir.mkdir(parents=True, exist_ok=True)

        self._geo_result = None
        self._geo_kind: Optional[str] = None
        self._geo_dims: Optional[tuple] = None
        self._materials = None
        self._mesh = None
        self._mesh_path: Optional[str] = None
        self._n_modes: int = 6
        self._c: float = 299792458.0
        self._disc = None
        self._solve_res = None
        self._post = None
        self._solution: Optional[Solution] = None
        self._mods_cache: Optional[SimpleNamespace] = None

    # ---- 子对象（对标 PyAEDT modeler / materials）-------------------------
    @property
    def modeler(self) -> Modeler:
        return Modeler(self)

    @property
    def materials(self) -> Materials:
        return Materials(self)

    @property
    def solution(self) -> Optional[Solution]:
        return self._solution

    # ---- 原生模块惰性加载（保持 import cavity 在无内核时也可成功）---------
    def _mods(self) -> SimpleNamespace:
        if self._mods_cache is None:
            try:
                import cavity.geo as geo
                import cavity.mesh_parse as mesh_parse
                import cavity.material as material
                import cavity.discretize as discretize
                import cavity.solve as solve
                import cavity.post as post
                import cavity.verify as verify
            except ImportError as exc:  # noqa: F841
                raise CavityDesignError(
                    "原生 `cavity` 扩展模块未找到。CavityDesign 需要已编译的 "
                    "cavity.pyd/.so（来自 core/ 经 pybind11 构建）。\n"
                    "  - 构建：cmake -S core -B build && cmake --build build "
                    "--target py_cavity_*\n"
                    "  - 或安装预编译 wheel。\n"
                    "底层错误: %s" % exc
                ) from exc
            self._mods_cache = SimpleNamespace(
                geo=geo, mesh_parse=mesh_parse, material=material,
                discretize=discretize, solve=solve, post=post, verify=verify,
            )
        return self._mods_cache

    # ---- 流程控制 ----------------------------------------------------------
    def setup(self, n_modes: int = 6, c: float = 299792458.0) -> "CavityDesign":
        """保存求解参数（模式数与光速）。"""
        if n_modes < 1:
            raise CavityDesignError("n_modes must be >= 1")
        self._n_modes = n_modes
        self._c = c
        return self

    def mesh(self, nx: int = 2, ny: int = 2, nz: int = 2,
             use_gmsh: bool = True) -> "CavityDesign":
        """生成网格。

        * Box 几何：默认用参考盒网格器（无需 gmsh）。
        * Cylinder/Step 几何：优先 gmsh CLI 子进程，失败回退到包围盒参考网格。
        """
        if self._geo_result is None:
            raise CavityDesignError("No geometry yet. Call modeler.add_box(...) first.")
        mods = self._mods()
        # 所有几何类型都优先用 gmsh（更准确，与 skills/recipes 一致）；
        # 仅当 gmsh 不可用或失败时才回退到参考盒网格器（粗略）。
        if use_gmsh and self._find_gmsh():
            try:
                self._build_gmsh_mesh(mods)
                return self
            except Exception as exc:  # noqa: F841
                _log.warning("gmsh mesh failed (%s); falling back to box mesher", exc)
        self._build_box_mesh(mods, nx, ny, nz)
        return self

    def analyze(self) -> Solution:
        """一键完成 离散化 -> 求解（含 scipy 回退）-> 后处理，并填充 solution。"""
        if self._mesh is None:
            raise CavityDesignError("No mesh yet. Call mesh() first.")
        mods = self._mods()

        mats = self._materials or mods.material.MaterialBuilder.make_default_library()
        self._materials = mats

        # 1) 离散化
        din = mods.discretize.DiscretizeInput()
        din.mesh = self._mesh
        din.materials = mats
        din.pec_walls = True
        din.region_of_tet_default = 0
        dres = mods.discretize.Discretizer().assemble(din)
        if not dres.ok or dres.empty():
            raise CavityDesignError("Discretization failed: %s" % (dres.error or "empty result"))
        self._disc = dres

        # 2) 求解（含 scipy 回退）
        sres = self._solve(dres, self._n_modes, self._c, mods)
        if not sres.ok or not sres.modes:
            raise CavityDesignError("Solve failed: %s" % (sres.error or "no modes found"))
        self._solve_res = sres

        # 3) 后处理（Q 因子 + VTK）
        self._post = self._run_post(mods, sres, dres, mats)
        self._solution = Solution(sres, self._post)
        # 落盘 modes.json（供 interactive-visualization 等下游消费）。
        self._write_modes_json()
        return self._solution

    def post_process(self) -> Solution:
        """显式重跑后处理（analyze 已内含；可在 analyze 之后再次调用）。"""
        mods = self._mods()
        if self._solve_res is None or self._disc is None:
            raise CavityDesignError("Nothing to post-process. Call analyze() first.")
        self._post = self._run_post(mods, self._solve_res, self._disc, self._materials)
        self._solution = Solution(self._solve_res, self._post)
        # 用后处理的真实模式标签（TE/TMxxx）覆盖 analyze 阶段的占位标签。
        self._write_modes_json()
        return self._solution

    def verify(self, mode: str, a: float, b: float, d: float,
               tol_pct: float = 0.1) -> VerifyReport:
        """与解析矩形腔基准比对，返回 VerifyReport（含 gate_pass 与逐模式 checks）。

        a/b/d 为腔体物理尺寸（米），需与几何的 w/h/深度 对应。
        """
        mods = self._mods()
        if self._post is None:
            self.post_process()
        bs = mods.verify.BenchmarkSpec()
        bs.name = "%s_rectangular" % mode
        bs.mode = mode
        bs.a = a
        bs.b = b
        bs.d = d
        bs.c = self._c
        vin = mods.verify.VerifyInput()
        vin.post = self._post
        vin.benchmark = bs
        vin.tol_pct = tol_pct
        res = mods.verify.verify(vin, str(self._workdir))
        if not res.ok:
            raise CavityDesignError("Verification failed: %s" % res.error)
        return VerifyReport(res)

    # ---- 交互式可视化联动（skills/interactive-visualization）----------------
    def visualize(self, mode=None, backend: str = "plotly",
                  operation: str = "preview",
                  params: Optional[dict] = None,
                  html_path: Optional[str] = None) -> str:
        """生成交互式 3D 可视化（依赖 ``skills/interactive-visualization``）。

        须在 ``analyze()``（及可选的 ``post_process()``）之后调用。本方法会在
        工作目录补齐可视化所需数据文件（``mesh.msh`` / ``modes.json`` /
        ``post_summary.json`` / ``field.vtk``），写出 Visualization_Command JSON，
        再调用 interactive-visualization 的 ``run_visualize.py`` 生成
        ``visualization.html`` 查看器。

        Args:
            mode: 选择可视化模式；``None``=基模，整数索引，或 ``"TE101"`` 之类标签。
            backend: ``"plotly"``（默认，纯前端 HTML）/ ``"pyvista"`` / ``"trame"``。
            operation: 可视化操作，默认 ``"preview"``；可选 ``slice`` / ``isosurface`` 等。
            params: 可选，传给可视化后端的操作参数（如 ``{"field": "E_magnitude"}``）。
            html_path: 保留参数（输出固定写到工作目录 ``visualization.html``）。
        Returns:
            str: 生成的交互式 HTML 查看器路径（工作目录下的 ``visualization.html``）。
        """
        if self._solution is None:
            raise CavityDesignError("Nothing to visualize. Call analyze() first.")
        # 1) 保证下游数据齐备
        self._write_modes_json()
        self._ensure_mesh_msh()
        # 2) 定位可视化脚本（GPL 隔离：仅子进程调用，绝不 import 该 skill）
        script = self._find_visualize_script()
        if script is None:
            raise CavityDesignError(
                "interactive-visualization skill 未找到。请确认 "
                "skills/interactive-visualization/scripts/run_visualize.py 存在。"
            )
        command = {
            "run_dir": str(self._workdir),
            "backend": backend,
            "operation": operation,
        }
        if mode is not None:
            command["mode"] = self._resolve_mode(mode)
        if params is not None:
            command["params"] = params
        cmd_path = self._workdir / "visualization_command.json"
        with open(cmd_path, "w", encoding="utf-8") as f:
            json.dump(command, f, indent=2)
        proc = subprocess.run(
            [sys.executable, str(script), str(cmd_path), str(self._workdir)],
            capture_output=True, text=True,
        )
        status = None
        status_path = self._workdir / "viz_status.json"
        if status_path.exists():
            try:
                status = json.loads(status_path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                status = None
        if proc.returncode != 0 or (status is not None and status.get("result") == "failed"):
            detail = (status or {}).get("error") if status else None
            detail = detail or proc.stderr or proc.stdout
            raise CavityDesignError("Visualization failed:\n%s" % detail)
        return str(self._workdir / "visualization.html")

    def _resolve_mode(self, mode):
        """把可视化模式选择解析为 DataLoader 能识别的形式。

        - ``int`` / ``None``：原样透传；
        - 若 ``modes.json`` 已含该字符串标签，原样透传（如后处理标记的真实 ``TE101``）；
        - 否则尝试把 ``TE/TMmnp`` 按矩形腔解析频率映射到最近的求解模式整数索引。
        """
        if mode is None or isinstance(mode, int) or not isinstance(mode, str):
            return mode
        mp = self._workdir / "modes.json"
        if mp.exists():
            try:
                data = json.loads(mp.read_text(encoding="utf-8"))
                labels = [m.get("label") for m in data.get("modes", [])]
                if mode in labels:
                    return mode
            except Exception:
                pass
        idx = self._mode_label_to_index(mode)
        return idx if idx is not None else mode

    def _mode_label_to_index(self, label):
        """矩形腔：将 ``TE/TMmnp`` 映射到频率最近的求解模式整数索引。"""
        import re
        if self._geo_dims is None or self._solution is None:
            return None
        m = re.fullmatch(r"(TE|TM)\s*(\d)\s*(\d)\s*(\d)",
                         label.upper().replace(" ", ""))
        if not m:
            return None
        mi, ni, pi = int(m.group(2)), int(m.group(3)), int(m.group(4))
        w, h, dd = self._geo_dims
        if w <= 0 or h <= 0 or dd <= 0:
            return None
        f_an = (self._c / 2.0) * math.sqrt((mi / w) ** 2 + (ni / h) ** 2 + (pi / dd) ** 2)
        best_i, best_diff = None, None
        for i, mv in enumerate(self._solution.modes):
            diff = abs(mv.f - f_an)
            if best_diff is None or diff < best_diff:
                best_diff, best_i = diff, i
        return best_i

    def _write_modes_json(self) -> None:
        """把已求解的模式（频率 + 本征向量 + 标签）落盘为 modes.json。

        标签优先采用后处理阶段标记的真实 ``TE/TMxxx``；若尚未后处理则退化为
        ``analyze`` 阶段的占位标签（``M0`` …）。
        """
        if self._solution is None:
            return
        post_modes = getattr(self._post, "modes", None)
        modes = []
        for i, mv in enumerate(self._solution.modes):
            label = mv.label
            if post_modes is not None and i < len(post_modes):
                plabel = getattr(post_modes[i], "label", "") or ""
                if plabel:
                    label = plabel
            modes.append({
                "label": label,
                "frequency_hz": float(mv.f),
                "eigenvector": [float(x) for x in mv.field],
            })
        path = self._workdir / "modes.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"modes": modes}, f, indent=2)

    def _ensure_mesh_msh(self) -> None:
        """保证工作目录存在 ``mesh.msh``（Gmsh 模式复制，盒网格模式写出）。"""
        msh = self._workdir / "mesh.msh"
        if self._mesh_path is not None:
            src = Path(self._mesh_path)
            if src.resolve() != msh.resolve():
                shutil.copy(src, msh)
            return
        if self._mesh is not None:
            self._dump_mesh_msh22(self._mesh, msh)
            return
        raise CavityDesignError("No mesh available for visualization.")

    @staticmethod
    def _dump_mesh_msh22(mesh, path) -> None:
        """把内存中的 Mesh（nodes/tets）写出为 Gmsh MSH 2.2 ASCII 文件。"""
        import numpy as np
        nodes = np.array(
            [[float(v.x), float(v.y), float(v.z)] for v in mesh.nodes],
            dtype=float,
        )
        try:
            tets = np.asarray(mesh.tets, dtype=int)
        except (TypeError, ValueError):
            tets = np.array(
                [[int(t[0]), int(t[1]), int(t[2]), int(t[3])] for t in mesh.tets],
                dtype=int,
            )
        n_nodes = int(nodes.shape[0])
        n_tets = int(tets.shape[0])
        lines = ["$MeshFormat", "2.2 0 8", "$EndMeshFormat",
                 "$Nodes", str(n_nodes)]
        for i in range(n_nodes):
            lines.append("%d %.17g %.17g %.17g"
                         % (i + 1, nodes[i, 0], nodes[i, 1], nodes[i, 2]))
        lines.append("$EndNodes")
        lines.append("$Elements")
        lines.append(str(n_tets))
        for j in range(n_tets):
            n1, n2, n3, n4 = (int(tets[j, 0]), int(tets[j, 1]),
                              int(tets[j, 2]), int(tets[j, 3]))
            lines.append("%d 4 0 %d %d %d %d"
                         % (j + 1, n1 + 1, n2 + 1, n3 + 1, n4 + 1))
        lines.append("$EndElements")
        Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")

    @staticmethod
    def _find_visualize_script() -> Optional[Path]:
        """沿父目录向上查找 interactive-visualization 的 run_visualize.py。"""
        base = Path(__file__).resolve()
        for p in [base] + list(base.parents):
            cand = (p / "skills" / "interactive-visualization"
                    / "scripts" / "run_visualize.py")
            if cand.exists():
                return cand
        return None

    # ---- 内部辅助 ----------------------------------------------------------
    def _run_post(self, mods, sres, dres, mats):
        pin = mods.post.PostInput()
        pin.solve = sres
        pin.mesh = self._mesh
        pin.discretize = dres
        pin.materials = mats
        pin.c = self._c
        pres = mods.post.post_process(pin, str(self._workdir))
        if not pres.ok:
            raise CavityDesignError("Post-processing failed: %s" % pres.error)
        return pres

    def _solve(self, disc, n_modes, c, mods):
        # scipy eigsh 是稳健且快速的广义特征求解器，对小网格与大网格都正确，
        # 因此作为主求解器。仅当 scipy 不可用时，才回退到 C++ 参考求解器。
        sc = self._solve_scipy(disc, n_modes, c, mods)
        if sc is not None:
            return sc
        _log.warning("scipy unavailable; falling back to C++ reference solver")
        sin = mods.solve.SolveInput()
        sin.A = disc.A
        sin.B = disc.B
        sin.ndof = disc.ndof
        sin.n_modes = n_modes
        sin.c = c
        return mods.solve.solve(sin)

    @staticmethod
    def _modes_ok(res) -> bool:
        for m in res.modes:
            if not math.isfinite(m.f) or m.f <= 0 or not math.isfinite(m.omega):
                return False
            for v in m.field:
                if not math.isfinite(v):
                    return False
        return True

    def _solve_scipy(self, disc, n_modes, c, mods):
        try:
            import numpy as np
            import scipy.sparse as sp
            import scipy.sparse.linalg as spla
        except ImportError as exc:  # noqa: F841
            _log.warning("scipy unavailable; cannot run large-mesh eigsh fallback: %s", exc)
            return None
        n = disc.ndof
        k = min(n_modes, n - 1)
        if k < 1:
            return None
        # DiscretizeResult.A/B 已是“全对称存储”（每个 (i,j) 都含其 (j,i)），
        # 直接用 COO 构造即可，切勿再 A+A.T 对称化（会把非对角元翻倍）。
        A = sp.coo_matrix(
            (np.asarray(disc.A.v, dtype=float),
             (np.asarray(disc.A.i, dtype=int), np.asarray(disc.A.j, dtype=int))),
            shape=(n, n),
        ).tocsr()
        B = sp.coo_matrix(
            (np.asarray(disc.B.v, dtype=float),
             (np.asarray(disc.B.i, dtype=int), np.asarray(disc.B.j, dtype=int))),
            shape=(n, n),
        ).tocsr()
        # Spectral shift placed *inside* the physical band (just below the
        # lowest expected mode) and well above the (near-zero) null space.  This
        # keeps shift-invert stable and stops ARPACK from grabbing spurious
        # gradient modes / failing near sigma=0 (the old hard-coded sigma=1000
        # sat on the null-space cluster for denser meshes and crashed).  Any
        # residual near-zero eigenvalues are dropped by the w2<=0 filter below.
        sigma = self._spectral_shift(c)
        try:
            vals, vecs = spla.eigsh(A, k=k, M=B, sigma=sigma,
                                    mode="cayley", which="LM")
        except Exception as exc:  # noqa: F841
            _log.warning("eigsh(shift=%.3g) failed (%s); retrying with which='SM'", sigma, exc)
            try:
                vals, vecs = spla.eigsh(A, k=k, M=B, which="SM")
            except Exception as exc2:  # noqa: F841
                _log.warning("eigsh 'SM' fallback failed: %s", exc2)
                return None
        order = np.argsort(vals)
        modes = []
        for rank, idx in enumerate(order):
            w2 = float(vals[idx].real)
            if not np.isfinite(w2) or w2 <= 0:
                continue
            omega = math.sqrt(w2)
            f = c * omega / (2.0 * math.pi)
            field = [float(x) for x in np.asarray(vecs[:, idx].real).ravel()]
            mode = mods.solve.Mode()
            mode.index = rank
            mode.omega = omega
            mode.f = f
            mode.field = field
            modes.append(mode)
        out = mods.solve.SolveResult()
        out.ok = True
        out.modes = modes
        out.error = ""
        return out

    def _spectral_shift(self, c) -> float:
        """Geometry-based spectral shift for the eigensolve.

        Estimates the lowest rectangular-cavity TE101-like eigenfrequency from the
        two largest cavity dimensions and returns sigma = 0.9 * k1^2, placing the
        shift safely between the (near-zero) null space and the first physical mode
        so shift-invert (which='LM') converges to the lowest physical modes.
        """
        try:
            dims = sorted(float(d) for d in self._geo_dims if d and d > 0)
        except (AttributeError, TypeError, ValueError):
            dims = []
        if len(dims) >= 2:
            f_low = c / 2.0 * math.sqrt(1.0 / dims[-1] ** 2 + 1.0 / dims[-2] ** 2)
            k1 = 2.0 * math.pi * f_low / c
            return (k1 ** 2) * 0.9
        return 1.0  # conservative positive fallback

    @staticmethod
    def _find_gmsh() -> Optional[str]:
        return shutil.which("gmsh") or shutil.which("gmsh.exe")

    def _build_box_mesh(self, mods, nx, ny, nz) -> None:
        w, h, d = self._geo_dims
        spec = mods.mesh_parse.BoxMeshSpec(w, h, d, nx, ny, nz)
        self._mesh = mods.mesh_parse.generate_box_mesh(spec)
        self._mesh_path = None

    def _build_gmsh_mesh(self, mods) -> None:
        gmsh_exe = self._find_gmsh()
        if not gmsh_exe:
            raise CavityDesignError("gmsh executable not found on PATH")
        brep = self._geo_result.brep_path
        geo_path = self._workdir / ("%s.geo" % self.project)
        geo_path.write_text('Merge "%s";\n' % brep)
        msh = self._workdir / ("%s.msh" % self.project)
        # 用 shell=True 以便兼容 Windows 上以 .bat/.cmd 包装的 gmsh 启动器。
        cmd = '"%s" "%s" -3 -format msh2 -o "%s"' % (gmsh_exe, geo_path, msh)
        _log.info("running: %s", cmd)
        subprocess.run(cmd, shell=True, check=True,
                       timeout=_GMSH_TIMEOUT, capture_output=True)
        pr = mods.mesh_parse.MeshParser.parse(str(msh))
        if not pr.ok:
            raise CavityDesignError("gmsh mesh parse failed: %s" % pr.error)
        self._mesh = pr.mesh
        self._mesh_path = str(msh)
