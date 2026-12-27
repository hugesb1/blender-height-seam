# Height Seam Lab · Blender 高度接缝实验室

**在 Blender 里用同一张高度图对照四种 UV 补边，保留原始网格、材质和贴图。** 适合在 Substance 3D Painter 中制作高度、在 Blender 里用 Bump 表现凹凸的工作流。

[下载安装包](https://github.com/hugesb1/blender-height-seam/releases/download/v1.0.0/height_seam-1.0.0.zip) · [中文使用手册](docs/GUIDE.md) · [实验报告和数据](docs/REPORT.md) · [English](#english)

| 导出时的补边 | 跨岛取两圈 |
|---|---|
| ![原始补边，中间有一条竖直的明暗分界](docs/ORIGINAL.png) | ![同样的凹槽，改用两圈跨岛补边](docs/BOTH.png) |

上图用仓库里的[合成样例](examples/)在 Blender 实际渲染。观察中间偏上的横沟与竖沟相交处。这个样例的第一圈已正确，第二圈刻意重复了第一圈。研究报告另有真实材质测试，二者数据分开呈现。

## 这件工具解决什么

高度图看上去接得很好，打光之后却出现细线。原因之一是 Bump 根据邻近高度计算坡度，UV 岛外的几个像素也可能参与。插件根据两侧共享的网格边，从另一座 UV 岛读取高度，把它填到当前岛外。沿缝方向由相同的网格顶点确定。

- **不用替换原文件。** 在新场景中比较，随时返回原场景。导出时拒绝覆盖同名文件。
- **控制变量。** 四组共用同一中性灰材质、Cubic 插值、Bump 节点和光照。只切换高度贴图。
- **可以核对结果。** 面板列出可匹配的边数和两圈各自改动的像素数。结果仍是标量高度图，可另存浮点 EXR。

## 三分钟试用

1. 下载上面的安装包，保留 ZIP 格式。Blender 中打开 **编辑 → 偏好设置 → 插件**，点右上角菜单，选 **从磁盘安装 / Install from Disk**，选择 ZIP 并启用 **Height Seam Lab**。不要选 GitHub 自动生成的 Source code 压缩包。
2. 下载[练习包](https://github.com/hugesb1/blender-height-seam/releases/download/v1.0.0/height-seam-example.zip)，解压后导入 `coupon.obj`。选中这个网格，在物体模式下按 **N → Height Seam**。
3. 点 **载入高度并对照**，选择 `coupon.exr`。保持默认的精确匹配，凹凸距离设为 `0.11`。不要勾选“仅标记的缝”，OBJ 示例没有保存 Blender 的标记。
4. 在新场景里按小键盘句点聚焦物体，按 **Z → 渲染**。正对平面放大中心，切换 **1 原补边** 和 **2 只换第二圈**。这个样例应显示 `R1 0` 和 `R2 128`。
5. 需要把结果用于自己的材质时，点 **导出新 EXR**，然后把导出的图用 Non-Color 和 Cubic 读入，接到 Bump 的 Height 输入。点 **返回原场景** 可回到原物体。

## 四个按钮怎么选

| 按钮 | 变化 | 用途 |
|---|---|---|
| 1　原补边 | 不更改高度值 | 每次判断都回到这里核对 |
| 2　只换第二圈 | 保留第一圈 | 测试较远的采样是否牵涉接缝 |
| 3　两圈都换 | 第一、二圈都从对方岛内取值 | 第一圈也有问题时对照 |
| 4　只换第一圈 | 保留第二圈 | 单独检查最近的一圈 |

对照的是补边带的位置，不是平滑强度。若其他位置变差，应保留原图。**哪一组更好取决于具体 UV 和材质。**

## 能用在哪些模型上

- Blender 扩展，声明最低版本 4.2，实测 **Windows · Blender 5.1.2**。使用 Blender 自带的 NumPy，无需联网或安装其他库。
- 单个网格、单材质槽、一个 0–1 UV 区域、无重叠、无修改器或形态键。最多 15 万三角面、4194304 个图像像素，建议先试 1K。源图按红通道读取。
- 默认精确模式针对横平竖直、边落在像素边界、两侧长度与采样位置相配的边，支持旋转和方向翻转。常见斜边可能全部跳过。文件选择器里的**近似匹配**是实验功能，详见[限制说明](docs/GUIDE.md#限制与排查)。
- 插件处理 Height，不能直接修补切线空间法线 RGB。网格硬边、岛内三角面明暗分界、真实置换开裂等问题需要另查。

## English

Height Seam Lab compares cross-island padding on **scalar height maps** before Blender's native Bump node. The source material is untouched. A new scene holds four packed float images and one shared Cubic/Bump setup. Switch between the original, second ring only, both rings, and first ring only. Export the selected result to a **new** EXR.

Install the release ZIP from disk in Blender. Select an unmodified, single-material mesh in Object Mode. Open **3D Viewport → N → Height Seam → Load height & compare**. Choose an EXR, PNG or TIFF height map. Use Rendered shading. For the [sample](examples/) use distance 0.11 and leave both options off.

Exact mode needs pixel-aligned, axis-parallel paired UV edges with matching scale and phase. Approximate mode assumes local UV similarity and can skip ambiguous samples. Use one non-overlapping 0–1 tile, at most 4,194,304 pixels and 150,000 triangles. This is a diagnostic aid, not a guarantee of seam-free shading.

## 代码与验证

[测试步骤](tests/README.md) · [插件源代码](height_seam/) · [测量表](docs/padding.csv) · [GPL-3.0-or-later](LICENSE)

反馈问题时请附 Blender 版本、纹理尺寸、是否开启近似匹配、面板统计和同机位对照。请勿上传无权公开的工程或素材。
