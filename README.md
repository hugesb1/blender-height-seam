# Height Seam Lab · Blender 高度接缝实验室

**在 Painter 里画高度，在 Blender 里检查和修正跨 UV 岛的凹凸明暗接缝。** v1.1 新增「同点同坡度」三组对照，保留 v1.0 的四组跨岛补边。所有预览都在独立场景里的网格副本上生成。

[下载 v1.1.0 插件](https://github.com/hugesb1/blender-height-seam/releases/download/v1.1.0/height_seam-1.1.0.zip) · [练习包](https://github.com/hugesb1/blender-height-seam/releases/download/v1.1.0/height-seam-example.zip) · [中文操作手册](docs/GUIDE.md) · [实验报告](docs/REPORT.md) · [English](#english)

| 1　只换第二圈 | 2　共用坐标 | 3　共用坐标和表面坡度 |
|:---:|:---:|:---:|
| [![原坐标，原生凹凸](docs/SECOND.png)](docs/SECOND.png) | [![新坐标，原生凹凸](docs/JOINED.png)](docs/JOINED.png) | [![新坐标，共享表面坡度](docs/SURFACE.png)](docs/SURFACE.png) |

点击图片看原尺寸，重点看正中间的竖线。三张图由 Blender 用同一份[公开练习模型](examples/slope.obj)渲染。右半边有意压窄，两侧每个像素覆盖的实际距离不同。第 2 和第 3 组的高度图逐字节相同。第 3 组直接用节点计算法线，绕过原生 Bump。

## 为什么高度已经对上，光影还会断？

沿坡面走，左边每走 2 毫米升高 1 毫米，右边每走 1 毫米就升高 1 毫米。即使在交点处高度相同，两边的坡度也不同，反光便可能出现一条线。

插件先让两侧在同一张高度图中相邻，再根据网格的三维方向和距离，给共享顶点计算统一的表面坡度。最后在上下左右各偏移 1/16 个纹素读取高度，通过自定义节点组输出着色法线。**保留原 UV，额外建立一套高度专用 UV。**

在独立曲面样本上，安装版三组的局部法线跳变估计分别为 **1.149° → 0.388° → 0.013°**。最后一组落在两边正常区域的波动范围内。此结果限于所测边和视角。见[测量方法](docs/REPORT.md#实验三)及[数据表](docs/surface.csv)。

## 三分钟试用

1. 在 Blender 偏好设置 → 插件 → 右上角菜单 → **从磁盘安装** 中选择 `height_seam-1.1.0.zip` 并启用。安装包保持压缩状态。GitHub 自动生成的 Source code 不用于安装。
2. **解压练习包**，导入 `slope.obj`。在物体模式选中它，按 **N → Height Seam**。
3. 点 **同点同坡度 · 三组对照**，选择 `slope.exr`，凹凸距离设为 `0.11`。两个复选框都关闭。
4. 在新场景按小键盘句点聚焦，按 **Z → 渲染**。从正面放大平面中央，依次切换 1、2、3。默认显示第 3 组。练习模型对应 1 段共边和 4096 个岛内像素。
5. 需要保留完整效果时，选第 3 组，**另存为新的 .blend 文件**。EXR 只包含高度，无法带走额外 UV、网格属性和节点。[如何接入工作材质](docs/GUIDE.md#使用第-3-组的结果)

## 选择适合的模式

| 模式 | 适用情形 | 保留结果 |
|---|---|---|
| 同点同坡度 · 三组 | 两座 UV 岛可按整像素对齐，原生凹凸仍有线 | 保留预览副本上的 UV、属性和节点组 |
| 跨岛补边 · 四组 | 要测试第一圈、第二圈的作用，或必须沿用原 UV | 导出新 EXR，Non-Color → Cubic → Bump |

第二套练习用 `coupon.obj` 和 `coupon.exr`，选「跨岛补边」，凹凸距离同样设为 0.11。四个按钮分别对应原补边、只换第二圈、两圈都换、只换第一圈。这个样例预期 R1 改动 0、R2 改动 128。可查看[原图](docs/ORIGINAL.png)和[两圈处理图](docs/BOTH.png)。

## 使用限制

- Windows · Blender 5.1.2 已实测。扩展清单最低版本为 4.2，其他版本尚未逐一验证。依赖 Blender 自带 NumPy，离线可用。
- 单个无修改器、无形态键、至多一个材质槽的网格，一套活动的无重叠 0–1 UV。最多 15 万三角面、4194304 个图像像素，先试 1K。支持 EXR、PNG、TIFF，取红色通道。
- 三组模式一次处理一对可对齐的 UV 岛。要求共边平滑、原始缩放已应用、轴对齐、像素相位匹配、排布空间足够。有多组候选时，用标记筛选目标。**任意斜边、任意展开方式和 UDIM 暂不支持。**
- 四组模式保留实验性斜边近似匹配。两种模式均不直接修补切线空间法线 RGB、模型硬边或真实几何裂缝。

## English

Height Seam Lab compares height-map seams in Blender. Install the **extension ZIP** from disk. Extract the separate example ZIP, import `slope.obj`, select it in Object Mode, then use **N → Height Seam → Shared surface · 3 views**. Choose `slope.exr`, set distance to 0.11, leave both options off and use Rendered shading.

1. Original UV and second-ring padding with native Bump.
2. Joined height UV with native Bump.
3. Same image and UV, using shared surface gradients and four Cubic taps instead of native Bump.

**Save a new .blend to keep the full result.** The image alone does not carry the additional UV, corner vectors or shader graph. Exact mode joins one pair of pixel-aligned, axis-parallel charts with matching scale and phase. Apply scale on a copy first. Use one non-overlapping 0–1 tile with room for the joined charts. The original four padding controls remain under **Padding · 4 views**, with the `coupon` sample.

[源代码](height_seam/) · [测试步骤](tests/README.md) · [补边数据](docs/padding.csv) · [坡度数据](docs/surface.csv) · [GPL-3.0-or-later](LICENSE)
