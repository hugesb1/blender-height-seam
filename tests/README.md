# 如何验证

下面的命令从仓库根目录执行。命令名 `blender` 可以换成本机程序的完整路径。用新的后台进程和未使用的输出文件夹，不要在工作场景的控制台执行脚本。

## 算法测试

使用有 NumPy 的 Python 3 环境。脚本只加载数值算法和数学样例，无需安装 Blender 插件。

```sh
python -B -m unittest discover -s tests -v
```

覆盖旋转、顶点顺序、边标记筛选、非整数采样位置、冲突保护与错误输入。合成样例刻意把岛外第二圈写成第一圈的重复值。期望值为一对可匹配边，第一圈不变，第二圈改变 128 个像素。源数组应保持原样。

## Blender 端到端测试

验证 v1.2 的法线生成和修复。需要仓库中的 `examples/slope.obj` 和 `slope.exr`。运行时从独立的空白工程开始，输出目录必须不存在。

```sh
blender -b --factory-startup --disable-autoexec -t 1 --python-exit-code 1 --python tests/blender_normals.py -- scratch-normal --render
```

使用安装包测试时在末尾追加 `--installed`。脚本会故意重复导出同名文件，预期出现一次拒绝覆盖提示，前一份文件的 SHA-256 应保持原样。成功会显示 `NORMAL_OK`，并生成三帧演示、三幅 Cycles 实拍、控制图和 `normal_metrics.json`。另一个 `reload-test.blend` 只用于测试插件场景重开。检查 `interior_changed` 应为 0。测试还对比了 DirectX 和 OpenGL 两种输入的输出。

在未加载插件的后台进程中，可用下列命令再次渲染演示。Windows 下把示例路径改成相应的本地路径。

```sh
blender -b --factory-startup --disable-autoexec -t 1 scratch-normal/Height-Seam-Demo.blend -o //verify_### -f 1,2,3
```

先检查新版三组模式。下面的脚本创建 `slope.obj` 和 `slope.exr`，通过 Blender 的 OBJ 导入器读回网格。自动测试共边端点的 UV 和向量属性、三个按钮的真实节点连接、两张相同的图集 EXR、保存重开和返回原场景。默认显示表面坡度，成功会输出 `SURFACE_OK`。加入 `--render` 可重建首页的三幅对照图。

```sh
blender -b --factory-startup --disable-autoexec -t 1 --python-exit-code 1 --python tests/blender_surface.py -- scratch-surface --render
```

再检查四组模式和 `coupon` 练习包。

```sh
blender -b --factory-startup --disable-autoexec -t 1 --python-exit-code 1 --python tests/blender_smoke.py -- scratch-test --render
```

输出目录必须不存在，上级目录必须存在。成功时末尾会看到 `SMOKE_OK` 和 Blender 版本。此命令从仓库源码临时注册插件，生成与 `examples/` 对应的 OBJ、EXR、四张导出图和独立测试工程。加上 `--render` 会生成首页使用的两张灰度对照图。测试把主光、环境、相机和采样固定下来，两次渲染只切换图片。面板自动创建的交互预览有补光，实际画面会不同。

脚本会检查原始网格和材质、面板调用、逐像素浮点回读、拒绝覆盖已有 EXR、返回原场景、保存和重新载入后的四组切换。测试环境为 Windows 与 Blender 5.1.2。跨版本或不同渲染设备不要求 PNG 逐字节相同。

## 打包和验证

先创建空的 `build` 目录。

```sh
blender -b --factory-startup --disable-autoexec -t 1 --command extension build --source-dir height_seam --output-dir build
blender -b --factory-startup --disable-autoexec -t 1 --command extension validate build/height_seam-1.2.0.zip
```

若已在隔离的用户扩展库 `user_default` 中安装 ZIP，可把测试命令最后一段替换为 `-- scratch-installed --installed --render`，以验证安装版。若尚未安装，请按[首页说明](../README.md)安装。

## 如何核对曲面实验

[新版三组测量](../docs/surface.csv)按模式、方向和放大倍数分类，查看第 3 组的 `edge_extrap_deg`，并与同一行的两侧外推参考值对比。有限间距的 `edge_pair_deg` 单独比较。横向和纵向的样本数不同。

[报告](../docs/REPORT.md)给出拍摄和取样条件。[数据表](../docs/padding.csv)的每一行对应一种补边与一种法线采样间距。只在相同间距下比较。以 5 px 组为例，角度降幅可用 `1 − Second.edge_angle_deg / Orig.edge_angle_deg` 求出。原始曲面和商用材质未公开，独立合成样例仅验证流程和补边行为。
