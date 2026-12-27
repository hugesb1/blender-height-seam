# Height Seam Lab · Blender 高度与法线接缝实验室

**让一条凹槽跨过 UV 缝后，打光时也能连起来。** Blender 插件可以从高度图生成原 UV 上的切线空间法线，也能单独修复现有法线图的岛外补边。导出 16 位 OpenGL PNG，最长边 4096。离线运行，不需要额外安装 Python 库。

[下载 v1.2.0 插件](https://github.com/hugesb1/blender-height-seam/releases/download/v1.2.0/height_seam-1.2.0.zip) · [免安装三帧演示](https://github.com/hugesb1/blender-height-seam/releases/download/v1.2.0/Height-Seam-Demo.blend) · [练习包](https://github.com/hugesb1/blender-height-seam/releases/download/v1.2.0/height-seam-example.zip) · [Blender 与 Painter 操作手册](docs/NORMALS.md) · [English](#english)

## v1.2 · 先看同一张法线图

| 第 1 帧 · 向外重复第一排 | 第 2 帧 · 修复岛外法线 | 第 3 帧 · 高度实时计算 |
|:---:|:---:|:---:|
| [![原图正中间有一条竖线](docs/REPEAT.png)](docs/REPEAT.png) | [![修复补边后的原生法线材质](docs/REPAIRED.png)](docs/REPAIRED.png) | [![参考表面](docs/REFERENCE.png)](docs/REFERENCE.png) |

点开图片看正中央的竖线。三帧使用同一网格、相机和光照，均由 Blender Cycles 渲染。前两帧只换法线贴图，**岛内 65,536 个像素保持一致，改变了 1,040 个岛外像素**。第 3 帧用共享坡度作参考。下载演示工程后切到相机视图，按 **Z → 渲染**，在时间轴输入 1、2、3。演示工程的帧号与下方插件的按钮编号分开使用。

### 已经有法线贴图

1. 在 Blender 偏好设置 → 插件 → 从磁盘安装，选择上方的插件 ZIP。另行解压练习包，导入 `slope.obj`。
2. 物体模式选中网格，按 **N → Height Seam → 仅修法线补边**，选择 `slope_repeat_GL16.png`。这是 OpenGL 图，保持 DirectX 关闭。
3. 原图旁生成 `slope_repeat_GL16_HSL_GL16.png`。在新场景切换原图和修复图。大于 2K 的图或 DirectX 输入只写文件。已有同名结果会另取新名。

### 手里有高度图

在同一面板选择 **同点同坡度 → 第 3 组 → 生成法线 · GL16 PNG**。勾选「打包并预览」后可用第 4 个按钮检查原生 Normal Map 的结果。导出的 PNG 使用**原 UV**。EXR 高度图和 PNG 法线的使用方式不同。

### 在 Substance 3D Painter 里用

在项目副本中导入 PNG 作为纹理，选择 OpenGL，保持工作分辨率与贴图一致，放到 **纹理集设置 → 网格贴图 → 法线**。对照时关闭额外的 Height 和图层 Normal。已有高模烘焙法线的项目请先保留原槽位，避免丢掉另一份细节。

Adobe 明确说明，[3D 空间比邻会对 Normal 通道回退到 2D](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/interface/texture-set/texture-set-settings)。同一张图经填充层和网格法线槽进入 Painter 时，原补边的作用可能不同。[实测对照、适用范围与原理](docs/NORMALS.md) · [数据](docs/normal_metrics.json)

## 高度预览 · 三组对照

| 1　只换第二圈 | 2　共用坐标 | 3　共用坐标和表面坡度 |
|:---:|:---:|:---:|
| [![原坐标，原生凹凸](docs/SECOND.png)](docs/SECOND.png) | [![新坐标，原生凹凸](docs/JOINED.png)](docs/JOINED.png) | [![新坐标，共享表面坡度](docs/SURFACE.png)](docs/SURFACE.png) |

点击图片看原尺寸，重点看正中间的竖线。三张图由 Blender 用同一份[公开练习模型](examples/slope.obj)渲染。右半边有意压窄，两侧每个像素覆盖的实际距离不同。第 2 和第 3 组的高度图逐字节相同。第 3 组直接用节点计算法线，绕过原生 Bump。

## 为什么高度已经对上，光影还会断？

沿坡面走，左边每走 2 毫米升高 1 毫米，右边每走 1 毫米就升高 1 毫米。即使在交点处高度相同，两边的坡度也不同，反光便可能出现一条线。

插件先让两侧在同一张高度图中相邻，再根据网格的三维方向和距离，给共享顶点计算统一的表面坡度。最后在上下左右各偏移 1/16 个纹素读取高度，通过自定义节点组输出着色法线。**保留原 UV，额外建立一套高度专用 UV。**

在独立曲面样本上，安装版三组的局部法线跳变估计分别为 **1.149° → 0.388° → 0.013°**。最后一组落在两边正常区域的波动范围内。此结果限于所测边和视角。见[测量方法](docs/REPORT.md#实验三)及[数据表](docs/surface.csv)。

## 三分钟试用高度工作流

1. 在 Blender 偏好设置 → 插件 → 右上角菜单 → **从磁盘安装** 中选择 `height_seam-1.2.0.zip` 并启用。安装包保持压缩状态。GitHub 自动生成的 Source code 不用于安装。
2. **解压练习包**，导入 `slope.obj`。在物体模式选中它，按 **N → Height Seam**。
3. 点 **同点同坡度 · 三组对照**，选择 `slope.exr`，凹凸距离设为 `0.11`。两个复选框都关闭。
4. 在新场景按小键盘句点聚焦，按 **Z → 渲染**。从正面放大平面中央，依次切换 1、2、3。默认显示第 3 组。练习模型对应 1 段共边和 4096 个岛内像素。
5. 需要保留完整效果时，选第 3 组，**另存为新的 .blend 文件**。EXR 只包含高度，无法带走额外 UV、网格属性和节点。[如何接入工作材质](docs/GUIDE.md#使用第-3-组的结果)

## 选择适合的模式

| 模式 | 适用情形 | 保留结果 |
|---|---|---|
| 仅修法线补边 | 已有 RGB 法线图，保持岛内不变 | 新的 GL16 PNG，原 UV |
| 生成法线 | 需要把第 3 组带到其他软件 | 按 1×、2× 或 4× 重新采样，原 UV |
| 同点同坡度 · 三组 | 两座 UV 岛可按整像素对齐，原生凹凸仍有线 | 保留预览副本上的 UV、属性和节点组 |
| 跨岛补边 · 四组 | 要测试第一圈、第二圈的作用，或必须沿用原 UV | 导出新 EXR，Non-Color → Cubic → Bump |

第二套练习用 `coupon.obj` 和 `coupon.exr`，选「跨岛补边」，凹凸距离同样设为 0.11。四个按钮分别对应原补边、只换第二圈、两圈都换、只换第一圈。这个样例预期 R1 改动 0、R2 改动 128。可查看[原图](docs/ORIGINAL.png)和[两圈处理图](docs/BOTH.png)。

## 使用限制

- Windows · Blender 5.1.2 已实测。扩展清单最低版本为 4.2，其他版本尚未逐一验证。依赖 Blender 自带 NumPy，离线可用。
- 单个无修改器、无形态键、至多一个材质槽的网格，一套活动的无重叠 0–1 UV。最多 15 万三角面。高度输入上限 4194304 像素，先试 1K。高度支持 EXR、PNG、TIFF，取红色通道。法线 PNG 输入和输出每边最多 4096。
- 三组模式一次处理一对可对齐的 UV 岛。要求共边平滑、原始缩放已应用、轴对齐、像素相位匹配、排布空间足够。有多组候选时，用标记筛选目标。**任意斜边、任意展开方式和 UDIM 暂不支持。**
- 四组高度模式保留实验性斜边近似匹配。独立的法线修复器可尝试旋转、斜边和镜像 UV。它依赖共用顶点、平滑的面角法线和可写的岛外间距。不能恢复缺失的岛内细节或消除真实几何裂缝。压缩、缩小和不同着色器需要另测。

## English

Install [the Blender extension ZIP](https://github.com/hugesb1/blender-height-seam/releases/download/v1.2.0/height_seam-1.2.0.zip) from disk. Extract the [example ZIP](https://github.com/hugesb1/blender-height-seam/releases/download/v1.2.0/height-seam-example.zip) separately. Import `slope.obj`, select it in Object Mode and press **N → Height Seam**. You can also open the standalone demo without installing the add-on. Look at the center seam in Rendered view on frames 1, 2 and 3.

**Existing normal** — choose **Repair normal padding** and `slope_repeat_GL16.png`. The new sibling file ends in `_HSL_GL16.png`. The repair fits exterior texels only. For DirectX input, enable the −Y option once. Output is always OpenGL +Y. Supports 8/16-bit opaque RGB PNG up to 4096 on each axis. Oblique and mirrored cuts are experimental.

**Height** — choose **Shared surface · 3 views**. Select `slope.exr`, set distance to 0.11, leave both options off and use Rendered shading.

1. Original UV and second-ring padding with native Bump.
2. Joined height UV with native Bump.
3. Same image and UV, using shared surface gradients and four Cubic taps instead of native Bump.
4. In view 3, choose **Bake normal · GL16 PNG**. The optional fourth view displays the packed PNG through a standard Normal Map node on the original split UVs. Use 4× for the sample.

**Painter** — try the file in a copy via **Texture Set Settings → Mesh Maps → Normal** at matching resolution, OpenGL, with no extra Height or Normal contribution. Keep the original bake if the slot is in use. Adobe documents a 2D fallback for the layer Normal channel. [Workflow, measurements and limits](docs/NORMALS.md#english).

**Save a new .blend to keep the full result.** The image alone does not carry the additional UV, corner vectors or shader graph. Exact mode joins one pair of pixel-aligned, axis-parallel charts with matching scale and phase. Apply scale on a copy first. Use one non-overlapping 0–1 tile with room for the joined charts. The original four padding controls remain under **Padding · 4 views**, with the `coupon` sample.

[源代码](height_seam/) · [测试步骤](tests/README.md) · [补边数据](docs/padding.csv) · [坡度数据](docs/surface.csv) · [GPL-3.0-or-later](LICENSE)
