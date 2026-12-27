# 把跨岛凹凸带回原 UV

[主页](../README.md) · [扩展与免安装演示](https://github.com/hugesb1/blender-height-seam/releases/tag/v1.2.0) · [高度模式](GUIDE.md) · [复现步骤](../tests/README.md) · [English](#english)

如果你只想亲眼看一下，下载 `Height-Seam-Demo.blend`，用 Blender 5.1.2 打开。进相机视图，按 **Z → 渲染**。在时间轴输入第 1、2、3 帧。盯着画面正中央那道穿过深色凹槽的竖线。工程已经把两张 PNG、参考高度和节点打包在内，不需要安装插件。

| 1　重复最靠岛内的一排 | 2　只修岛外 | 3　直接从高度求坡度 |
|:---:|:---:|:---:|
| [![重复补边](REPEAT.png)](REPEAT.png) | [![法线修边](REPAIRED.png)](REPAIRED.png) | [![实时参考](REFERENCE.png)](REFERENCE.png) |

前两帧只换法线贴图。第三帧使用同一模型、相机和光照，直接计算参考方向。演示帧号和插件的面板按钮互相独立。

## 选哪条路

| 手里的数据 | 建议从这里开始 | 结果 |
|---|---|---|
| 已有 Blender 生成的好法线，放进 Painter 后出现细线 | 先试下文的网格法线槽 | 原 PNG 可以直接保留 |
| 已有法线，原位置凹凸跨 UV 边时错开 | 仅修法线补边 | 保留岛内，另写一份 GL16 PNG |
| 只有高度图，凹凸依赖第 3 组节点 | 从第 3 组生成法线 | 原 UV 上的新法线图 |
| 平滑灰模不接任何贴图也有线 | 先检查几何、分裂法线与三角化 | 补边无法修补硬边和裂口 |

## Blender 操作

从发布页下载扩展 ZIP。进入偏好设置 → 插件 → 右上菜单 → 从磁盘安装，选 `height_seam-1.2.0.zip`。保持安装包压缩，单独解压练习包。建议在独立工程操作，源文件保留副本。

### 已有法线

1. 导入 `slope.obj`，在物体模式选中网格，确认活动 UV 是原始分岛 UV。
2. 按 **N → Height Seam → 仅修法线补边**。选择 `slope_repeat_GL16.png`。这个文件人为把两边的岛内边缘各向外重复了四排，便于观察。练习时「仅标记的缝」与 DirectX 均关闭。
3. 在原图旁找到新写的 `slope_repeat_GL16_HSL_GL16.png`。有同名文件时自动追加编号。对照版本放在练习包的 `expected` 目录中。
4. 对于不超过 2048 × 2048 的 OpenGL 输入，可打包原图和结果，在独立场景的面板切换。按小键盘句号聚焦，在渲染视图中放大。大图与 DirectX 输入跳过双图预览，生成的文件可以手动接到下述节点上。
5. 处理自己的网格时，可先标记目标边，再选「仅标记的缝」。若未标记则保持关闭。遇到无可用像素或拟合验证失败，请先查明原因，不要反复处理同一张结果图。

输入为 RGB 8/16 位 PNG 或完全不透明的 RGBA PNG。DirectX 输入勾选一次 −Y 转换，输出统一为 **OpenGL +Y、16 位 RGB PNG**。保持原值指相同方向约定下的岛内 RGB 数值。8 位扩展为等值的 16 位，DirectX 的绿色通道会整体翻转，Alpha 不作为数据通道保留。

### 从高度生成法线

1. 在原网格的物体模式下按 **N → Height Seam → 同点同坡度**，试用 `slope.obj` 和 `slope.exr`，凹凸距离设为 `0.11`。第 3 组建立一套连续的高度专用 UV 和面角坡度，在独立副本预览。
2. 确认第 3 组在目标边上正确，再点 **生成法线 · GL16 PNG**，选择一个未占用的新文件名。示例选择 **4×**，把 128 × 128 高度场采样到 512 × 512。1K 高度也可以选 4× 输出 4K，2K 可选 2×。每个输出像素都重新求方向。提高采样密度不会恢复源图缺失的细节。
3. 开启「打包并预览」，面板会出现第 4 个按钮。3 是实时参考，4 读取刚保存的 PNG，使用原 UV 和原生 Normal Map。调整距离后请重新导出。导出器只计算插件提供的标准第 3 组，不能烘焙任意改写后的节点树。低内存机器可关闭预览。
4. 其他 Blender 材质接法为 **原 UV → 图像纹理（非彩色数据、Cubic、Extend）→ 法线贴图（切线空间、同一原 UV、强度 1）→ 原理化 BSDF 的法线**。如果网格里有多套 UV，在图像纹理和法线贴图两个节点上明确指定同一套原 UV。
5. 此 PNG 已包含这一路高度细节。不要再把相同的高度叠一次。若保留其他独立细节，请在加入之前保存基准画面。

## Substance 3D Painter 对照

**先试原图换槽。** 操作限定在工程副本。网格贴图法线槽只能放一个底层输入，如果已有高模细节，先保留原烘焙图。未经合成的新图会替代那一路。

1. 用相同三角化的模型、分岛 UV、平滑法线与一致的切线约定。使用 OpenGL 法线项目。将 PNG 作为纹理导入当前工程。把目标纹理集设成与 PNG 一致的分辨率，练习包为 512，4K 贴图为 4096。
2. 在 **纹理集设置 → 网格贴图 → 法线** 指定 `slope_repeat_GL16.png`。用材质视图检查。保持中性材质、固定相机与灯光。关闭所有额外 Height 和图层 Normal 输出，先排除重复叠加。
3. 只换成修复后的 `slope_repeat_GL16_HSL_GL16.png`，然后换回原图。若开关前后始终没有变化，先检查该槽是否参与当前着色、纹理集与网格是否对应。
4. 再用同一张修复图，单独对照填充层 Normal 和网格贴图 Normal。切到填充层测试时，清空**副本**的网格法线槽，确认填充资源也设成 OpenGL。两路不要同时叠加。两次视角、照明与工作分辨率都保持不变。
5. 若要交给其他引擎，优先使用 Blender 输出的 PNG，并保留原始 UV。另测目标引擎的压缩、绿色方向、缩小时的过滤和切线生成。需要低分辨率时，在目标尺寸重新求解。

### 为什么有 3D 空间比邻还会出现这条缝

法线纹理中的 RGB 表示方向在当前切线基底下的分量。两个 UV 岛旋转或镜像时，同一三维方向可能对应完全不同的 RGB。直接搬运颜色无法完成基底变换。

Adobe 在[纹理集设置的 UV padding 说明](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/interface/texture-set/texture-set-settings)中指出，Normal 通道会回退到二维填充。[法线绘制说明](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/painting/advanced-channel-painting/normal-map-painting)区分了图层法线和烘焙网格法线。填充层读取的是输入资源，图层叠加后会形成新的通道结果。即使输入文件已经补过边，也不能假设它的岛外像素会一直保留。

[生成纹理集和导出纹理分别有补边控制](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/technical-support/workflow-issues/export-issues/texture-dilation-or-padding)。导出时的 [No padding / passthrough](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/export/export-window/export-settings)保留当前纹理状态，不能找回前面已经改变的像素。插件本身在 Blender 中运行，不更改 Painter 的填充规则。

## 核对效果

### 可公开复现的合成练习

两个岛在 UV 中相差 90°，右侧表面在模型空间更窄。相机和光照固定，控制组从同一张第 3 组烘焙图出发。采样位置按同一条三维边的参数对应。测量点与求解点错开，以 16 位量化后的结果为准。

| 512 × 512 练习图 | 修复前 | 修复后 |
|---|---:|---:|
| 双线性近似下的平均方向差 | 4.9983° | 0.0017° |
| Cubic 近似下的平均方向差 | 5.1996° | 0.0019° |
| 发生改变的岛内像素 | — | 0 / 65,536 |

这两行角度来自数值模型。上方三张灰度图才是实际的 Cycles 输出。[完整读数](normal_metrics.json)中的 `bake` 记录生成阶段的修正，`repair` 记录对重复补边图的独立修正。两组起始补边不同。[复现脚本](../tests/blender_normals.py)同时检查输入保护、原生材质连线、重复导出、直接读回和重新打开。

### 早期独立 4K 研究

下列数据来自另一份曲面实验，使用 Blender 5.1.2 和 Painter 12.1.2。它记录了开发动机，不能用于承诺本插件在任意模型上的表现。原项目、原网格和用户纹理没有随练习包发布。

- 4096 纹理集中用填充层对照，8K 读入和原生 4K 读入都看得到线。该视角下两者的灰度跳变约为 4.90 和 5.05，按 0–255 计。
- 保持 4K 原图与网格不变，另一固定视角中，填充层的灰度跳变约为 4.98，网格法线槽约为 0.25。仍用网格法线槽，只把同侧岛内的第一排复制到岛外第一排，3,240 个像素改变，灰度跳变回到 5.02。恢复原图后画面逐像素复原。
- 独立诊断视图在 4 倍近景按 907 行外推两侧方向，填充层、原图网格槽和针对该模型单独优化的网格槽约为 3.653°、0.077° 和 0.007°。该模型专用方案还针对较宽的采样范围做过外圈补偿。公开插件改用通用边界拟合，未复刻这些专用数据。
- 同一幅 4K 图直接缩到较小分辨率时，原先的边界约束可能失效。早期填充层的不同导出也并非总是产生相同补边。仅凭一次导出无法定位 Painter 内部处理顺序。

## 算法和限制

沿网格拓扑找到共享两端顶点的平滑边，用同一个参数插值两侧 UV、切线和法线。每一侧先在自己的 UV 上按滤波权重取纹素，随后按各自的 TBN 变换到共同的物体空间。优化目标包括两侧方向差、相对参考的偏移和改动幅度。没有高度参考时，用输入两侧方向的中间方向作为弱约束。计算过程采用分块迭代，最后在不同的采样点上重新测两个过滤模型。估计值来自理想化的双线性与三次 B 样条重建，不能替代视口。

- 仅修法线模式不需要拼接两岛。试过镜像、旋转和斜边，强剪切、严重拉伸、极斜切线和复杂交点没有完全连续的保证。只调整两个采样核能读到的空白像素。按纹素中心判断覆盖，保护被三角形覆盖的位置。小于一个像素的交叠仍请用 UV 编辑器检查。
- 高度模式沿用 v1.1 的对齐约束。单次拼接一对轴对齐且可按整数像素匹配的岛，其他边使用普通外扩。高度最多 4,194,304 像素。法线输入与输出最大边长为 4096。
- 使用一个无重叠的 0–1 纹理集、一个网格、最多一个材质槽。网格至多 15 万三角面，所有 UV 边界单侧长度之和最多 40 万纹素。先在副本上应用缩放和修改器。禁止形态键。不要把物理上断开的两个面当作同一条共边。
- 岛间最好留出超过四个像素。发生冲突的补边会跳过，硬边与未配对边也会跳过。多个边分批求解，读数是整组抽样统计。检查每个重要交点，尤其是边的末端。
- 运算在 CPU 同步完成。大图会占用额外内存。先用小图验证条件，关闭不需要的打包预览。改用不同尺寸时需要另测。程序不会为引擎生成专用 mip 链。

## English

**Try the [standalone Blender demo](https://github.com/hugesb1/blender-height-seam/releases/download/v1.2.0/Height-Seam-Demo.blend)** in Rendered camera view. Frame 1 repeats each island's nearest interior row. Frame 2 uses the corrected normal PNG. Frame 3 evaluates a continuous height atlas and shared gradients directly. These are timeline frames, separate from the add-on's view buttons.

**Repair an existing map.** Import the sample `slope.obj`, select it in Object Mode and choose **N → Height Seam → Repair normal padding**. Pick `slope_repeat_GL16.png`. The sibling output ends in `_HSL_GL16.png` with a unique suffix if the name is taken. Choose −Y for DirectX input only. RGB 8/16 and fully opaque RGBA PNG are accepted. Output is RGB16 OpenGL. Automatic comparison requires +Y input at most 2048 per axis.

**Bake height.** Use **Shared surface** with `slope.exr`, distance 0.11. In view 3 choose **Bake normal**, choose 4× for the 512 example and save under a new name. The optional fourth button loads the packed output on the original split UV. Re-export after a distance change. Use Non-Color, Cubic, Extend and a tangent Normal Map node with the same original UV.

**Painter.** In a project copy use matching mesh, triangulation, split normals, UVs, resolution and OpenGL +Y. Import the output as a texture and assign it under **Texture Set Settings → Mesh Maps → Normal**. Back up any existing bake first. Disable extra Height and Normal sources during the comparison. Toggle between the two GL files in that slot, keeping the light and camera fixed. Adobe documents a [2D fallback for the layer Normal channel](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/interface/texture-set/texture-set-settings). A fill layer can change the behavior of a supplied border.

**Scope.** The repair compares filtered directions from both tangent frames at the same physical edge positions. Covered texel centers remain fixed. It uses two approximate filters and verifies the quantized result on a separate grid. The [sample measurements](normal_metrics.json) are numerical estimates. The earlier 4K Painter experiment used a separate asset and a custom fit. No universal zero-error claim. Test the actual renderer, mipmaps, handedness and compression. Use one non-overlapping 0–1 tile with room for padding and smooth shared mesh edges. Height joining requires an aligned chart pair. Normal-only repair can also try oblique and mirrored charts.
