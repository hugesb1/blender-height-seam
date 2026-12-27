# Height Seam Lab · 练习包

[下载 Blender 插件](https://github.com/hugesb1/blender-height-seam/releases/tag/v1.2.0) · [法线操作与 Painter 对照](https://github.com/hugesb1/blender-height-seam/blob/v1.2.0/docs/NORMALS.md)

本目录是合成数据。全套练习不需要购买素材。解压到可写目录，另开空白 Blender 工程，导入 `slope.obj`，在物体模式选中网格。使用默认 OBJ 导入设置。

- **修复已有法线**　按 N → Height Seam → 仅修法线补边。选 `slope_repeat_GL16.png`，保持 DirectX 和「仅标记的缝」关闭。结果写在原图旁。看正中间的一条缝。
- **从高度生成法线**　返回原场景。点击「同点同坡度」，选择 `slope.exr`，距离设为 0.11。第 3 组点击「生成法线」，选择 4× 并指定一个新的 PNG 文件名。点击第 4 个按钮对照。
- **旧版高度实验**　另行导入 `coupon.obj`，在「跨岛补边」中使用 `coupon.exr`。距离也设为 0.11。
- **Painter**　导入 `slope.obj`，使用 OpenGL，工作尺寸 512，Normal 放在「纹理集设置 → 网格贴图 → 法线」。在材质视图中只切换原图和修复图，避免重复叠加 Normal 或 Height。

练习包的 `expected` 子目录放有两张参考结果。仓库源码的 examples 目录则把两张参考图放在本目录中。文件名已存在时修复器会自动加编号。

| 文件 | 含义 |
|---|---|
| `slope_repeat_GL16.png` | 把最内一排向岛外复制四排的控制图 |
| `slope_repeat_GL16_HSL_GL16.png` | 对控制图只修补边 |
| `slope_baked_GL16.png` | 直接从高度场按 4× 计算 |

**English** — Import `slope.obj` with default settings. Select it in Object Mode. Press N → Height Seam → Repair normal padding and select `slope_repeat_GL16.png`. Leave both seam filtering and DirectX off. To try the height route, return to the source scene and open `slope.exr` under Shared surface. Set distance to 0.11 and use view 3 to export at 4×. Compare the output on the original UVs. In Painter try the GL maps at 512 in the mesh normal slot without other normal or height sources.

Reproduce these inputs and outputs with the [test scripts](https://github.com/hugesb1/blender-height-seam/blob/v1.2.0/tests/README.md). The package contains original synthetic test assets distributed with Height Seam Lab under GPL-3.0-or-later.
