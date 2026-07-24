# 02 麦克斯韦方程、弱形式与棱边有限元基础

## 1. 从“场”开始理解

电磁仿真不是在追踪一个粒子，而是在整个空间求一组随位置变化的量。电场 \(\mathbf E(\mathbf r,t)\) 和磁场 \(\mathbf H(\mathbf r,t)\) 都是矢量场：每个空间点都有方向和大小。

四个基本场量的分工是：

- \(\mathbf E\)：单位电荷受到的电力倾向；
- \(\mathbf D\)：电场与材料极化共同形成的电通量；
- \(\mathbf H\)：与电流和磁场环流相关的场；
- \(\mathbf B\)：真正穿过面积的磁通密度。

在线性、各向同性材料中：

\[
\mathbf D=\varepsilon\mathbf E,
\qquad
\mathbf B=\mu\mathbf H,
\qquad
\mathbf J=\sigma\mathbf E.
\]

常写成：

\[
\varepsilon=\varepsilon_0\varepsilon_r,
\qquad
\mu=\mu_0\mu_r,
\qquad
c=\frac{1}{\sqrt{\mu_0\varepsilon_0}}.
\]

## 2. 四条麦克斯韦方程

### 2.1 微分形式

\[
\nabla\cdot\mathbf D=\rho
\]

高斯电定律：电荷是电通量的源。

\[
\nabla\cdot\mathbf B=0
\]

高斯磁定律：没有观察到孤立磁荷，磁力线没有起点和终点。

\[
\nabla\times\mathbf E=-\frac{\partial\mathbf B}{\partial t}
\]

法拉第定律：变化的磁场产生旋转型电场。

\[
\nabla\times\mathbf H=\mathbf J+\frac{\partial\mathbf D}{\partial t}
\]

安培—麦克斯韦定律：传导电流和变化的电场都产生磁场环流。

### 2.2 积分形式与直觉

\[
\oint_{\partial V}\mathbf D\cdot d\mathbf S
=\int_V\rho\,dV
\]

封闭表面流出的电通量等于内部总电荷。

\[
\oint_{\partial V}\mathbf B\cdot d\mathbf S=0
\]

任意封闭表面的净磁通为零。

\[
\oint_{\partial S}\mathbf E\cdot d\mathbf l
=-\frac{d}{dt}\int_S\mathbf B\cdot d\mathbf S
\]

闭合回路上的电场环流由穿过回路的磁通变化产生。

\[
\oint_{\partial S}\mathbf H\cdot d\mathbf l
=\int_S\mathbf J\cdot d\mathbf S
+\frac{d}{dt}\int_S\mathbf D\cdot d\mathbf S.
\]

这两种形式通过散度定理和 Stokes 定理联系。有限元弱形式本质上也在使用同一套积分思想。

## 3. 从麦克斯韦方程推导腔体本征问题

考虑无源区域：\(\rho=0\)，没有外加电流。采用 \(e^{j\omega t}\) 相量约定，有：

\[
\nabla\times\mathbf E=-j\omega\mu\mathbf H,
\]

\[
\nabla\times\mathbf H=(\sigma+j\omega\varepsilon)\mathbf E.
\]

先看无损情形 \(\sigma=0\)。由第一式：

\[
\mathbf H=-\frac{1}{j\omega}\mu^{-1}\nabla\times\mathbf E.
\]

代入第二式：

\[
\nabla\times\left(
-\frac{1}{j\omega}\mu^{-1}\nabla\times\mathbf E
\right)=j\omega\varepsilon\mathbf E.
\]

两边乘以 \(-j\omega\)，得到：

\[
\boxed{
\nabla\times\left(\mu^{-1}\nabla\times\mathbf E\right)
=\omega^2\varepsilon\mathbf E
}
\]

这不是“给定频率求场”的普通线性方程，而是“寻找哪些频率允许存在非零场”的本征值问题。

## 4. PEC 边界条件

理想导体内部电场为零。由界面切向连续性，导体表面的切向电场满足：

\[
\boxed{\mathbf n\times\mathbf E=0}
\]

这意味着电场可以垂直指向金属壁，但不能沿金属壁切向存在。对使用棱边自由度的有限元来说，位于 PEC 边界上的切向边自由度可以直接消去或固定为零。

真实金属电导率有限，场会以趋肤深度进入金属。常用表面阻抗近似：

\[
R_s=\sqrt{\frac{\omega\mu}{2\sigma}},
\qquad
\delta=\sqrt{\frac{2}{\omega\mu\sigma}}.
\]

当前项目的主本征问题以 PEC 为主，导体 Q 多在后处理中估算。对高精度商用计算，应验证表面损耗积分、场归一化和几何表面法向。

## 5. 为什么需要弱形式

强形式要求 \(\mathbf E\) 足够光滑，使二次旋度在每一点都有意义。网格上的分片多项式通常没有这么高的连续性。弱形式通过“乘测试函数并积分”，把一阶旋度从未知场的一部分转移到测试函数上，从而降低光滑性要求。

取测试函数 \(\mathbf F\)，从强形式出发：

\[
\int_\Omega
\mathbf F\cdot
\nabla\times(\mu^{-1}\nabla\times\mathbf E)\,d\Omega
=
\omega^2\int_\Omega
\mathbf F\cdot\varepsilon\mathbf E\,d\Omega.
\]

利用旋度的分部积分公式：

\[
\int_\Omega\mathbf F\cdot(\nabla\times\mathbf G)\,d\Omega
=
\int_\Omega(\nabla\times\mathbf F)\cdot\mathbf G\,d\Omega
-
\int_{\partial\Omega}(\mathbf n\times\mathbf F)\cdot\mathbf G\,d\Gamma.
\]

令 \(\mathbf G=\mu^{-1}\nabla\times\mathbf E\)。在 PEC 的本质边界条件与适当测试空间下，边界项消失，得到：

\[
\boxed{
\int_\Omega
(\nabla\times\mathbf F)\cdot\mu^{-1}(\nabla\times\mathbf E)\,d\Omega
=
\omega^2
\int_\Omega
\mathbf F\cdot\varepsilon\mathbf E\,d\Omega
}
\]

这就是项目装配矩阵的连续数学来源。

## 6. 函数空间：为什么是 \(H(\mathrm{curl})\)

弱形式只要求电场和它的旋度平方可积，因此自然空间为：

\[
H(\mathrm{curl},\Omega)
=\{\mathbf v\in[L^2(\Omega)]^3:
\nabla\times\mathbf v\in[L^2(\Omega)]^3\}.
\]

跨单元界面需要连续的是**切向分量**，而不是三个笛卡尔分量全部连续。普通节点有限元属于 \(H^1\)，会强制整个矢量在节点式意义下连续，这与电磁场的自然连续性不匹配，容易产生伪模和错误边界行为。

Nédélec 棱边元把自由度放在边上：

\[
e_i=\int_{\text{edge }i}\mathbf E\cdot d\mathbf l.
\]

共享同一条边的相邻单元共享同一个自由度，因此自然保证切向连续。

## 7. 一阶四面体 Nédélec 基函数

设四面体的重心坐标为 \(L_1,L_2,L_3,L_4\)。有向边 \(i\rightarrow j\) 的 Whitney/Nédélec 一阶基函数可写为：

\[
\mathbf N_{ij}=L_i\nabla L_j-L_j\nabla L_i.
\]

其旋度为常矢量：

\[
\nabla\times\mathbf N_{ij}
=2\nabla L_i\times\nabla L_j.
\]

局部电场展开为：

\[
\mathbf E_h|_K=\sum_{e=1}^{6}x_e\mathbf N_e.
\]

每个四面体有 6 条边，因此一阶四面体棱边元有 6 个局部自由度。

### 7.1 边方向为什么是核心契约

基函数与边的方向有关。若全局规定边方向为“较小节点编号指向较大节点编号”，局部四面体中的边方向与全局方向相反时，对应基函数或自由度必须乘以 \(-1\)。

如果装配时做了方向规范化，后处理重构场时却忘记同样的符号，可能出现：

- 频率看似合理；
- 场图在单元界面跳变；
- 能量、旋度和 Q 积分错误；
- 模式相关性比较失真。

因此“边标识 + 方向符号”必须作为显式数据契约在离散和后处理之间传递。

## 8. 单元矩阵与全局装配

对一个四面体单元 \(K\)，局部矩阵为：

\[
A_{ij}^{(K)}=
\int_K
(\nabla\times\mathbf N_i)\cdot
\mu_r^{-1}
(\nabla\times\mathbf N_j)\,dV,
\]

\[
B_{ij}^{(K)}=
\int_K
\mathbf N_i\cdot
\varepsilon_r
\mathbf N_j\,dV.
\]

按全局边编号装配后：

\[
A\mathbf x=\lambda B\mathbf x.
\]

PEC 边界上的边自由度被消去，剩余自由度称为 free DOF。矩阵应满足以下基本性质：

- \(A\) 对称、半正定；
- \(B\) 对称、在自由空间上正定；
- 非零模式满足 \(\mathbf x^T A\mathbf x>0\)；
- 理想情况下不同模态在 B 内积下正交。

## 9. 零空间与伪模

因为：

\[
\nabla\times\nabla\phi=0,
\]

所有梯度场都落在 curl-curl 算子的零空间中。离散矩阵 \(A\) 因此天然半正定，会出现大量接近零的特征值。这些不是腔体物理谐振。

处理方法包括：

- 使用相容的 de Rham 离散序列和棱边元；
- 对零/近零本征值进行物理过滤；
- 用显式 nullspace 告知 PETSc/SLEPc；
- 施加散度约束或使用混合形式；
- 使用合适的谱变换，避免 shift 落在零空间簇上；
- 检查模式的残差、散度指标和能量组成。

需要注意：棱边元提供正确的 \(H(\mathrm{curl})\) 相容性，但并不意味着“自动解决一切散度问题”。网格拓扑、边界条件、离散序列和求解器配置仍然重要。

## 10. 特征值求解与 shift-invert

我们通常只需要最低若干个正本征值，而矩阵可能有数十万或更多自由度。稠密求解成本约为 \(O(n^3)\)，只适合小模型。生产路径应使用稀疏迭代特征值求解器。

shift-invert 将：

\[
A\mathbf x=\lambda B\mathbf x
\]

变换为：

\[
(A-\sigma B)^{-1}B\mathbf x
=\frac{1}{\lambda-\sigma}\mathbf x.
\]

靠近目标 \(\sigma\) 的本征值被映射为绝对值很大的量，更容易由 Krylov 方法找到。代价是需要反复求解 \((A-\sigma B)\) 线性系统。

选择 \(\sigma\) 时要避免接近梯度零空间；也不能离目标频段太远。一个可解释的初值是依据几何包围盒估算最低物理模，再把 shift 放在零空间与第一物理模之间。

## 11. 误差、残差与归一化

对计算得到的 \((\lambda,\mathbf x)\)，可定义相对残差：

\[
r=\frac{\|A\mathbf x-\lambda B\mathbf x\|_2}
{\|A\mathbf x\|_2+|\lambda|\|B\mathbf x\|_2}.
\]

残差回答“代数方程解得准不准”，但不回答“连续物理问题离散得准不准”。粗网格也能得到很小的代数残差，却仍有很大频率误差。

常见归一化方式：

- Euclidean：\(\mathbf x^T\mathbf x=1\)；
- B-归一化：\(\mathbf x^T B\mathbf x=1\)；
- 单位储能：令总时均电磁能为某个固定值；
- 最大场归一化：用于可视化，但不适合功率或 Q 比较。

跨工具比较场型时必须先统一相位/符号和归一化。

## 12. 模式简并、排序与追踪

高度对称的腔体可能有相同或非常接近的本征频率，称为简并或近简并模式。仅按频率排序会在网格变化或参数扫描时发生模式交换。

建议使用 B 内积下的模式相关性：

\[
\mathrm{MAC}(\mathbf x,\mathbf y)
=\frac{|\mathbf x^H B\mathbf y|^2}
{(\mathbf x^H B\mathbf x)(\mathbf y^H B\mathbf y)}.
\]

MAC 接近 1 表示场型高度相似。商用参数扫描应结合频率邻近、MAC 和对称性特征追踪模式，而不是永远取第 0 个模式。

## 13. TE、TM 与矩形腔解析解

相对于选定传播/轴向方向：

- TE：轴向电场为零；
- TM：轴向磁场为零；
- TEM：轴向电场和磁场都为零，单连通封闭空腔通常不存在非平凡 TEM 模。

矩形 PEC 腔解析频率：

\[
f_{mnp}=\frac{1}{2\sqrt{\mu\varepsilon}}
\sqrt{\left(\frac{m}{a}\right)^2+
      \left(\frac{n}{b}\right)^2+
      \left(\frac{p}{d}\right)^2}.
\]

真空中 \(1/\sqrt{\mu\varepsilon}=c\)。若腔体均匀填充相对介电常数 \(\varepsilon_r\) 和相对磁导率 \(\mu_r\)，频率约缩放为：

\[
f\propto\frac{1}{\sqrt{\varepsilon_r\mu_r}}.
\]

## 14. Q 因子与损耗

品质因数定义：

\[
Q=\omega\frac{W}{P_{\mathrm{loss}}},
\]

其中 \(W\) 是储能，\(P_{\mathrm{loss}}\) 是每秒平均损耗功率。多种独立损耗近似满足：

\[
\frac{1}{Q_{\mathrm{total}}}
=\frac{1}{Q_c}+\frac{1}{Q_d}+\frac{1}{Q_r}+\cdots.
\]

导体损耗常用：

\[
P_c=\frac{1}{2}\int_{\partial\Omega}R_s|\mathbf H_t|^2\,dS.
\]

介质损耗可由损耗角正切 \(\tan\delta\) 表示。均匀弱损耗介质中常有数量级估计 \(Q_d\approx1/\tan\delta\)，但非均匀场和局部材料必须做能量加权积分。

## 15. 网格与收敛

网格误差取决于：

- 单元尺寸相对于介质内波长；
- 几何曲率和尖角；
- 材料界面；
- 局部场奇异性；
- 元阶次和网格质量。

一个可靠的网格收敛实验应至少计算三档网格：

| 档位 | 目的 |
|---|---|
| 粗 | 快速发现配置错误和目标频段 |
| 中 | 形成可比较结果 |
| 细 | 判断频率变化是否低于容差 |

相邻两档频率变化：

\[
\Delta f_\%=100\frac{|f_h-f_{h/2}|}{|f_{h/2}|}.
\]

最终报告应同时给出单元数、自由度、最差网格质量、频率、残差和相邻网格变化，而不是只给一个频率数字。

## 16. 从理论映射到本项目

| 数学概念 | 项目模块 |
|---|---|
| \(\Omega\) 与边界 | `core/geo` |
| 四面体剖分 | `core/mesh_parse` / 外部 Gmsh |
| \(\varepsilon_r,\mu_r,\sigma,\tan\delta\) | `core/material` |
| Nédélec 基函数、A/B 装配、PEC DOF | `core/discretize` |
| \(A x=\lambda Bx\) | `core/solve` |
| 频率、Q、场重构与 VTK | `core/post` |
| 解析频率与门禁 | `core/verify` |
| 流程、状态和产物 | `core/orch`、Python facade、skills |

理解这张映射后，排错就不再是“仿真不对”，而能进一步定位为几何、网格、材料、装配、代数求解或验证定义中的具体问题。
